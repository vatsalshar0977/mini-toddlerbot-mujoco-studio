#pragma once
#include "Arduino.h"
struct Adafruit_PWMServoDriver {
  int last[16]; int ticks[16];
  Adafruit_PWMServoDriver(int=0x40){ for(int i=0;i<16;++i){last[i]=-1;ticks[i]=0;} }
  void begin(){}
  void setOscillatorFrequency(int){}
  void setPWMFreq(float){}
  void setPWM(int ch,int,int t){ if(ch>=0&&ch<16){ last[ch]=t; ticks[ch]=t; } }
};
