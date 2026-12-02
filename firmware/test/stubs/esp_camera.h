#pragma once
#include "Arduino.h"
#define ESP_OK 0
enum { PIXFORMAT_GRAYSCALE, FRAMESIZE_QQVGA, CAMERA_GRAB_LATEST, CAMERA_FB_IN_PSRAM };
struct camera_config_t {
  int ledc_channel, ledc_timer, pin_d0,pin_d1,pin_d2,pin_d3,pin_d4,pin_d5,pin_d6,pin_d7;
  int pin_xclk, pin_pclk, pin_vsync, pin_href, pin_sccb_sda, pin_sccb_scl, pin_pwdn, pin_reset;
  int xclk_freq_hz, pixel_format, frame_size, jpeg_quality, fb_count, grab_mode, fb_location;
};
struct camera_fb_t { unsigned char* buf; unsigned int len; int width, height, format; };
extern int g_cam_init_result;
inline int esp_camera_init(const camera_config_t*){ return g_cam_init_result; }
inline camera_fb_t* esp_camera_fb_get(){return nullptr;}
inline void esp_camera_fb_return(camera_fb_t*){}
