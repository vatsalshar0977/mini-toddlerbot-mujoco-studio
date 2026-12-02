#pragma once
#include "Arduino.h"
enum { MPU6050_RANGE_4_G, MPU6050_RANGE_500_DEG, MPU6050_BAND_21_HZ };
struct sensors_event_t { struct { float x,y,z; } acceleration, gyro; };
extern float g_acc_x, g_acc_y, g_acc_z;
struct Adafruit_MPU6050 {
  bool begin(int, void*){return true;}
  void setAccelerometerRange(int){} void setGyroRange(int){} void setFilterBandwidth(int){}
  void getEvent(sensors_event_t* a, sensors_event_t* g, sensors_event_t*){ 
    a->acceleration.x=g_acc_x; a->acceleration.y=g_acc_y; a->acceleration.z=g_acc_z;
    g->gyro.x=0; g->gyro.y=0; g->gyro.z=0; }
};
