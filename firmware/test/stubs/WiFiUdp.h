#pragma once
#include "Arduino.h"
extern int g_udp_writes;
extern unsigned char g_udp_buf[256];
extern int g_udp_len;
struct WiFiUDP {
  int begin(unsigned short){return 1;}
  int beginPacket(IPAddress, unsigned short){return 1;}
  int endPacket(){return 1;}
  int write(const unsigned char* b, unsigned int n){ g_udp_len=(int)n;
      for(unsigned int i=0;i<n && i<256;++i) g_udp_buf[i]=b[i]; ++g_udp_writes; return (int)n; }
  int parsePacket(){return 0;}
  int read(unsigned char*, unsigned int){return 0;}
  IPAddress remoteIP(){return IPAddress();}
  unsigned short remotePort(){return 4210;}
};
