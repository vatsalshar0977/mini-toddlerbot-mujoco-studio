// Dumps one real telemetry frame produced by firmware/src/main.cpp so the
// Python bridge decoder can be tested against actual firmware bytes.
// Driven by firmware/test/test_protocol.py - not meant to be run by hand.
#include <vector>
#include <vector>
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Preferences.h>
int g_udp_writes=0; unsigned char g_udp_buf[256]; int g_udp_len=0;
unsigned long g_millis=0,g_micros=0; int g_digital[64]={0}; int g_adc_mv=2300;
std::deque<int> g_serial_in; std::string g_serial_out; SerialT Serial; TwoWire Wire; WiFiT WiFi; EspT ESP;
int g_cam_init_result=0; float g_acc_x=0,g_acc_y=0,g_acc_z=9.81;
// capture the UDP frame the firmware writes

bool g_oe_write_before_pinmode = false;
#include "main.cpp"
int main(int argc, char** argv){
  setvbuf(stdout, nullptr, _IONBF, 0);
  setup();
  g_millis=1000; g_micros=1000000;
  g_acc_x=0.3f; g_acc_y=1.2f; g_acc_z=9.7f;
  for(int i=0;i<20;++i){ g_micros+=20000; g_millis+=20; loop(); }
  printf("udp writes=%d len=%d magic=%.4s\n", g_udp_writes, g_udp_len, (char*)g_udp_buf);
  if (g_udp_len <= 0) { fprintf(stderr, "probe: no telemetry was emitted\n"); return 2; }
  const char* out = (argc > 1) ? argv[1] : "mtb_frame.bin";
  FILE* o=fopen(out,"wb"); fwrite(g_udp_buf,1,g_udp_len,o); fclose(o);
  return 0;
}
