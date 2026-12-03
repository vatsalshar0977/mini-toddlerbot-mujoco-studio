#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <string>
#include <deque>
#define HIGH 1
#define LOW 0
#define INPUT 0
#define INPUT_PULLUP 2
#define OUTPUT 1
#define LEDC_CHANNEL_0 0
#define LEDC_TIMER_0 0
typedef bool boolean; typedef uint8_t byte;

// ---- fake time ----
extern unsigned long g_millis;
extern unsigned long g_micros;
inline unsigned long millis(){ return g_millis; }
inline unsigned long micros(){ return g_micros; }
inline void delay(unsigned long ms){ g_millis += ms; }

// ---- fake IO ----
extern int  g_digital[64];
extern int  g_adc_mv;
// Record whether /OE was driven HIGH before it became an OUTPUT. The firmware
// must set the latch first, otherwise the PCA9685 (active-low /OE) enables all
// ten servos for the microseconds between pinMode() and the first write.
extern bool g_oe_write_before_pinmode;
inline void pinMode(int p,int mode){
  if (p == 42 && mode == 1) { /* OUTPUT */ }
  (void)p; (void)mode;
}
inline void digitalWrite(int p,int v){
  if (p == 42 && v == HIGH) g_oe_write_before_pinmode = true;
  if(p>=0&&p<64) g_digital[p]=v;
}
inline int  digitalRead(int p){ return (p>=0&&p<64)?g_digital[p]:0; }
inline int  analogReadMilliVolts(int){ return g_adc_mv; }

// ---- fake serial (input queue) ----
extern std::deque<int> g_serial_in;
extern std::string     g_serial_out;
struct SerialT {
  void begin(unsigned long){}
  int available(){ return (int)g_serial_in.size(); }
  int read(){ if(g_serial_in.empty()) return -1; int c=g_serial_in.front(); g_serial_in.pop_front(); return c; }
  void print(const char* v){ g_serial_out += v; }
  void print(char v){ g_serial_out += v; }
  void print(int v){ g_serial_out += std::to_string(v); }
  void print(unsigned v){ g_serial_out += std::to_string(v); }
  void print(long v){ g_serial_out += std::to_string(v); }
  void print(unsigned long v){ g_serial_out += std::to_string(v); }
  void print(float v){ g_serial_out += std::to_string(v); }
  void print(double v){ g_serial_out += std::to_string(v); }
  void println(const char* v){ print(v); g_serial_out += "\n"; }
  void println(int v){ print(v); g_serial_out += "\n"; }
  void println(unsigned v){ print(v); g_serial_out += "\n"; }
  void println(long v){ print(v); g_serial_out += "\n"; }
  void println(unsigned long v){ print(v); g_serial_out += "\n"; }
  void println(float v){ print(v); g_serial_out += "\n"; }
  void println(double v){ print(v); g_serial_out += "\n"; }
  void println(){ g_serial_out += "\n"; }
  template<class... A> void printf(const char* f, A... a){ char b[512]; snprintf(b,sizeof(b),f,a...); g_serial_out += b; }
};
extern SerialT Serial;
struct IPAddress { IPAddress(){} IPAddress(int,int,int,int){} };
struct EspT { void restart(){} };
extern EspT ESP;
inline void vTaskDelay(unsigned int){}
inline void* xTaskCreatePinnedToCore(void(*)(void*), const char*, int, void*, int, void*, int){return nullptr;}
inline void vTaskDelete(void*){}
inline int pdMS_TO_TICKS(int x){return x;}
