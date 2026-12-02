#pragma once
#include "Arduino.h"
#define SSD1306_WHITE 1
#define SSD1306_BLACK 0
#define SSD1306_SWITCHCAPVCC 2
struct Adafruit_SSD1306 {
  Adafruit_SSD1306(int,int,void*,int){}
  bool begin(int,int){return true;}
  void clearDisplay(){} void display(){}
  void drawRect(int,int,int,int,int){} void drawCircle(int,int,int,int){}
  void fillRect(int,int,int,int,int){} void drawLine(int,int,int,int,int){}
  void fillRoundRect(int,int,int,int,int,int){}
  void setTextSize(int){} void setTextColor(int){} void setCursor(int,int){}
  template<class T> void print(T){} template<class T> void println(T){}
};
