#pragma once
#define LV_CONF_H
// The browser's canvas takes 32 bits a pixel (LVGL 9.6 names the format; LV_COLOR_DEPTH is derived from it).
#define LV_COLOR_FORMAT_DEFAULT LV_COLOR_FORMAT_XRGB8888
#define LV_USE_ARC 1
#define LV_USE_LABEL 1
#define LV_FONT_MONTSERRAT_14 1
#define LV_FONT_MONTSERRAT_28 1
#define LV_FONT_FMT_TXT_LARGE 1
#define LV_USE_DRAW_SW 1
#define LV_DRAW_SW_COMPLEX 1
#define LV_USE_LOG 0
#define LV_USE_OS LV_OS_NONE
#define LV_DEF_REFR_PERIOD 16
#define LV_BUILD_DEMOS 0
#define LV_BUILD_EXAMPLES 0
// The preview stops at a fault a screen would run into: LVGL's assertions, a NULL pointer, a failed allocation, and an
// object that is NULL or no longer in the widget tree (LV_CHECK_OBJ, LV_ASSERT_OBJ until LVGL 9.5), each with abort().
// Whether an object is of the class a call wants stays unchecked: LVGL 9.6.0's lv_arc.c does not compile with
// LV_USE_CHECK_OBJ_CLASSTYPE (it names an obj_class it does not have). LVGL's observer is off, as ESPHome has it on a
// screen, which also leaves out lv_span.c's binding that checks a span as an object.
#define LV_USE_OBSERVER 0
#define LV_USE_ASSERT 1
#define LV_USE_ASSERT_NULL 1
#define LV_USE_ASSERT_MALLOC 1
#define LV_USE_CHECK_ARG 1
#define LV_USE_CHECK_OBJ_CLASSTYPE 0
#define LV_USE_CHECK_OBJ_VALIDITY 1
#define LV_CHECK_ARG_ASSERT_ON_FAIL 1
#define LV_ASSERT_USE_CUSTOM_INCLUDE 1
#define LV_ASSERT_CUSTOM_INCLUDE <stdlib.h>
#define LV_ASSERT_HANDLER abort();
#define LV_MEM_SIZE (16 * 1024 * 1024)
