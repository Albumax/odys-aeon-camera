// SPDX-License-Identifier: GPL-2.0
/*
 * Driver for the GalaxyCore GC2035 camera sensor (8-bit parallel DVP), two of them at one address.
 * Draft by a local model (qwen4) after gc0308.c, corrected by hand.
 */

#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/pm_runtime.h>
#include <linux/regmap.h>

#include <media/v4l2-ctrls.h>
#include <media/v4l2-device.h>
#include <media/v4l2-fwnode.h>
#include <media/v4l2-subdev.h>

#include "gc2035_table.h"

#define GC2035_CHIP_ID_H	0xf0
#define GC2035_CHIP_ID_L	0xf1
#define GC2035_CHIP_ID		0x2035

#define GC2035_PIXEL_RATE	48000000

static int camera;
module_param(camera, int, 0644);
MODULE_PARM_DESC(camera, "0 rear, 1 front; used from the next start of the stream");

static const struct regmap_config gc2035_regmap_config = {
	.reg_bits = 8,
	.val_bits = 8,
};

static const struct v4l2_mbus_framefmt gc2035_formats[] = {
	{
		.width = 800, .height = 600,
		.code = MEDIA_BUS_FMT_UYVY8_2X8,
		.field = V4L2_FIELD_NONE,
		.colorspace = V4L2_COLORSPACE_SRGB,
	}, {
		.width = 1600, .height = 1200,
		.code = MEDIA_BUS_FMT_UYVY8_2X8,
		.field = V4L2_FIELD_NONE,
		.colorspace = V4L2_COLORSPACE_SRGB,
	},
};

struct gc2035 {
	struct v4l2_subdev sd;		/* first: the i2c client data is this pointer too */
	struct v4l2_ctrl_handler hdl;
	struct media_pad pad;
	struct device *dev;
	struct clk *clk;
	struct regmap *regmap;
	struct gpio_descs *pd_gpios;
	bool big;
};

static inline struct gc2035 *to_gc2035(struct v4l2_subdev *sd)
{
	return container_of(sd, struct gc2035, sd);
}

static void gc2035_sleep(struct gc2035 *gc2035)
{
	int i;

	for (i = 0; i < gc2035->pd_gpios->ndescs; i++)
		gpiod_set_value_cansleep(gc2035->pd_gpios->desc[i], 1);
}

static int gc2035_wake(struct gc2035 *gc2035, unsigned int cam)
{
	int ret;

	if (cam >= gc2035->pd_gpios->ndescs)
		return -EINVAL;

	gc2035_sleep(gc2035);
	ret = clk_set_rate(gc2035->clk, 24000000);
	if (!ret)
		ret = clk_prepare_enable(gc2035->clk);
	if (ret)
		return ret;
	msleep(10);
	gpiod_set_value_cansleep(gc2035->pd_gpios->desc[cam], 0);
	msleep(20);

	return 0;
}

static int gc2035_power_on(struct device *dev)
{
	return gc2035_wake(dev_get_drvdata(dev), READ_ONCE(camera));
}

static int gc2035_power_off(struct device *dev)
{
	struct gc2035 *gc2035 = dev_get_drvdata(dev);

	gc2035_sleep(gc2035);
	clk_disable_unprepare(gc2035->clk);

	return 0;
}

static int gc2035_read_id(struct gc2035 *gc2035)
{
	unsigned int hi, lo;
	int ret;

	ret = regmap_read(gc2035->regmap, GC2035_CHIP_ID_H, &hi);
	if (ret)
		return ret;

	ret = regmap_read(gc2035->regmap, GC2035_CHIP_ID_L, &lo);
	if (ret)
		return ret;

	dev_info(gc2035->dev, "id %02x%02x, clock %lu\n", hi, lo, clk_get_rate(gc2035->clk));

	return ((hi << 8) | lo) == GC2035_CHIP_ID ? 0 : -ENODEV;
}

static int gc2035_probe_sensor(struct gc2035 *gc2035, int cam,
			       const char *name)
{
	int ret;

	ret = gc2035_wake(gc2035, cam);
	if (ret)
		return ret;

	ret = gc2035_read_id(gc2035);
	dev_info(gc2035->dev, "%s sensor: %s (%d)\n", name, ret ? "not found" : "found", ret);

	gc2035_power_off(gc2035->dev);

	return ret;
}

static int gc2035_enum_mbus_code(struct v4l2_subdev *sd,
				 struct v4l2_subdev_state *sd_state,
				 struct v4l2_subdev_mbus_code_enum *code)
{
	if (code->index)
		return -EINVAL;

	code->code = MEDIA_BUS_FMT_UYVY8_2X8;

	return 0;
}

static int gc2035_enum_frame_size(struct v4l2_subdev *sd,
				  struct v4l2_subdev_state *sd_state,
				  struct v4l2_subdev_frame_size_enum *fse)
{
	if (fse->index >= ARRAY_SIZE(gc2035_formats))
		return -EINVAL;

	if (fse->code != gc2035_formats[fse->index].code)
		return -EINVAL;

	fse->min_width = fse->max_width = gc2035_formats[fse->index].width;
	fse->min_height = fse->max_height = gc2035_formats[fse->index].height;

	return 0;
}

static int gc2035_set_format(struct v4l2_subdev *sd,
			     struct v4l2_subdev_state *sd_state,
			     struct v4l2_subdev_format *fmt)
{
	struct gc2035 *gc2035 = to_gc2035(sd);
	const struct v4l2_mbus_framefmt *nearest;

	nearest = v4l2_find_nearest_size(gc2035_formats,
					 ARRAY_SIZE(gc2035_formats),
					 width, height,
					 fmt->format.width,
					 fmt->format.height);

	fmt->format = *nearest;
	*v4l2_subdev_state_get_format(sd_state, 0) = fmt->format;

	if (fmt->which == V4L2_SUBDEV_FORMAT_TRY)
		return 0;

	gc2035->big = nearest->height == 1200;

	return 0;
}

static int gc2035_init_state(struct v4l2_subdev *sd,
			     struct v4l2_subdev_state *sd_state)
{
	struct v4l2_mbus_framefmt *fmt =
		v4l2_subdev_state_get_format(sd_state, 0);

	*fmt = gc2035_formats[0];
	fmt->ycbcr_enc = V4L2_YCBCR_ENC_DEFAULT;
	fmt->quantization = V4L2_QUANTIZATION_DEFAULT;
	fmt->xfer_func = V4L2_XFER_FUNC_DEFAULT;

	return 0;
}

static const struct v4l2_subdev_pad_ops gc2035_pad_ops = {
	.enum_mbus_code = gc2035_enum_mbus_code,
	.enum_frame_size = gc2035_enum_frame_size,
	.get_fmt = v4l2_subdev_get_fmt,
	.set_fmt = gc2035_set_format,
};

static const struct v4l2_subdev_core_ops gc2035_core_ops = {
	.log_status = v4l2_ctrl_subdev_log_status,
};

static int gc2035_start_stream(struct gc2035 *gc2035)
{
	int ret;

	ret = pm_runtime_resume_and_get(gc2035->dev);
	if (ret < 0)
		return ret;

	ret = regmap_multi_reg_write(gc2035->regmap, gc2035_init_regs,
				     ARRAY_SIZE(gc2035_init_regs));
	if (ret)
		goto err_pm;

	msleep(20);

	if (gc2035->big)
		ret = regmap_multi_reg_write(gc2035->regmap, gc2035_uxga_regs,
					     ARRAY_SIZE(gc2035_uxga_regs));
	else
		ret = regmap_multi_reg_write(gc2035->regmap, gc2035_svga_regs,
					     ARRAY_SIZE(gc2035_svga_regs));
	if (ret)
		goto err_pm;

	/* outputs on last: lines longer than the receiver expects would run past the end of its buffer */
	ret = regmap_multi_reg_write(gc2035->regmap, gc2035_output_regs,
				     ARRAY_SIZE(gc2035_output_regs));
	if (ret)
		goto err_pm;

	ret = __v4l2_ctrl_handler_setup(&gc2035->hdl);
	if (ret)
		goto err_pm;

	return 0;

err_pm:
	pm_runtime_put(gc2035->dev);
	return ret;
}

static int gc2035_s_stream(struct v4l2_subdev *sd, int enable)
{
	struct gc2035 *gc2035 = to_gc2035(sd);
	struct v4l2_subdev_state *sd_state;
	int ret = 0;

	sd_state = v4l2_subdev_lock_and_get_active_state(sd);

	if (enable)
		ret = gc2035_start_stream(gc2035);
	else
		pm_runtime_put(gc2035->dev);

	v4l2_subdev_unlock_state(sd_state);

	return ret;
}

static const struct v4l2_subdev_video_ops gc2035_video_ops = {
	.s_stream = gc2035_s_stream,
};

static const struct v4l2_subdev_ops gc2035_subdev_ops = {
	.core	= &gc2035_core_ops,
	.pad	= &gc2035_pad_ops,
	.video	= &gc2035_video_ops,
};

static const struct v4l2_subdev_internal_ops gc2035_internal_ops = {
	.init_state = gc2035_init_state,
};

static int gc2035_bus_config(struct gc2035 *gc2035)
{
	struct device *dev = gc2035->dev;
	struct v4l2_fwnode_endpoint bus_cfg = {
		.bus_type = V4L2_MBUS_PARALLEL,
	};
	struct fwnode_handle *ep;
	int ret;

	ep = fwnode_graph_get_endpoint_by_id(dev_fwnode(dev), 0, 0, 0);
	if (!ep)
		return -EINVAL;

	ret = v4l2_fwnode_endpoint_parse(ep, &bus_cfg);
	fwnode_handle_put(ep);
	if (ret)
		return ret;

	return bus_cfg.bus.parallel.bus_width == 8 ? 0 : -EINVAL;
}

static int gc2035_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct gc2035 *gc2035;
	int ret, rear, front;

	gc2035 = devm_kzalloc(dev, sizeof(*gc2035), GFP_KERNEL);
	if (!gc2035)
		return -ENOMEM;

	gc2035->dev = dev;
	dev_set_drvdata(dev, gc2035);

	ret = gc2035_bus_config(gc2035);
	if (ret)
		return dev_err_probe(dev, ret, "bus config failed\n");

	gc2035->clk = devm_clk_get(dev, NULL);
	if (IS_ERR(gc2035->clk))
		return dev_err_probe(dev, PTR_ERR(gc2035->clk),
				     "failed to get clk\n");

	gc2035->pd_gpios = devm_gpiod_get_array(dev, "powerdown",
						GPIOD_OUT_HIGH);
	if (IS_ERR(gc2035->pd_gpios))
		return dev_err_probe(dev, PTR_ERR(gc2035->pd_gpios),
				     "failed to get powerdown gpios\n");

	gc2035->regmap = devm_regmap_init_i2c(client, &gc2035_regmap_config);
	if (IS_ERR(gc2035->regmap))
		return dev_err_probe(dev, PTR_ERR(gc2035->regmap),
				     "failed to init regmap\n");

	v4l2_i2c_subdev_init(&gc2035->sd, client, &gc2035_subdev_ops);
	gc2035->sd.internal_ops = &gc2035_internal_ops;
	gc2035->sd.flags |= V4L2_SUBDEV_FL_HAS_DEVNODE;

	v4l2_ctrl_handler_init(&gc2035->hdl, 1);
	v4l2_ctrl_new_std(&gc2035->hdl, NULL, V4L2_CID_PIXEL_RATE,
			  GC2035_PIXEL_RATE, GC2035_PIXEL_RATE, 1,
			  GC2035_PIXEL_RATE);
	gc2035->sd.ctrl_handler = &gc2035->hdl;
	if (gc2035->hdl.error) {
		ret = gc2035->hdl.error;
		goto fail_ctrl;
	}

	gc2035->sd.state_lock = gc2035->hdl.lock;
	gc2035->pad.flags = MEDIA_PAD_FL_SOURCE;
	gc2035->sd.entity.function = MEDIA_ENT_F_CAM_SENSOR;
	ret = media_entity_pads_init(&gc2035->sd.entity, 1, &gc2035->pad);
	if (ret)
		goto fail_ctrl;

	ret = v4l2_subdev_init_finalize(&gc2035->sd);
	if (ret)
		goto fail_media;

	/* Probe both sensors */
	rear = gc2035_probe_sensor(gc2035, 0, "rear");
	front = gc2035_probe_sensor(gc2035, 1, "front");
	if (rear && front) {
		ret = -ENODEV;
		goto fail_subdev;
	}
	if (rear)
		camera = 1;

	pm_runtime_enable(dev);		/* asleep now: the first stream wakes it */

	ret = v4l2_async_register_subdev(&gc2035->sd);
	if (ret)
		goto fail_rpm;

	return 0;

fail_rpm:
	pm_runtime_disable(dev);
fail_subdev:
	v4l2_subdev_cleanup(&gc2035->sd);
fail_media:
	media_entity_cleanup(&gc2035->sd.entity);
fail_ctrl:
	v4l2_ctrl_handler_free(&gc2035->hdl);
	return ret;
}

static void gc2035_remove(struct i2c_client *client)
{
	struct gc2035 *gc2035 = to_gc2035(i2c_get_clientdata(client));
	struct device *dev = &client->dev;

	v4l2_async_unregister_subdev(&gc2035->sd);
	v4l2_subdev_cleanup(&gc2035->sd);
	v4l2_ctrl_handler_free(&gc2035->hdl);
	media_entity_cleanup(&gc2035->sd.entity);

	pm_runtime_disable(dev);
	if (!pm_runtime_status_suspended(dev))
		gc2035_power_off(dev);
	pm_runtime_set_suspended(dev);
}

static const struct dev_pm_ops gc2035_pm_ops = {
	SET_RUNTIME_PM_OPS(gc2035_power_off, gc2035_power_on, NULL)
};

static const struct of_device_id gc2035_of_match[] = {
	{ .compatible = "galaxycore,gc2035" },
	{ /* sentinel */ }
};
MODULE_DEVICE_TABLE(of, gc2035_of_match);

static struct i2c_driver gc2035_i2c_driver = {
	.driver = {
		.name  = "gc2035",
		.pm = &gc2035_pm_ops,
		.of_match_table = gc2035_of_match,
	},
	.probe  = gc2035_probe,
	.remove = gc2035_remove,
};
module_i2c_driver(gc2035_i2c_driver);

MODULE_DESCRIPTION("GalaxyCore GC2035 Camera Sensor Driver");
MODULE_LICENSE("GPL");
