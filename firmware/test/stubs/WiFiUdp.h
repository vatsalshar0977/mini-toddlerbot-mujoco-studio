#pragma once
#include "Arduino.h"
struct WiFiUDP {
  int begin(unsigned short){return 1;}
  int beginPacket(IPAddress, unsigned short){return 1;}
  int endPacket(){return 1;}
  int write(const unsigned char*, unsigned int){return 0;}
  int parsePacket(){return 0;}
  int read(unsigned char*, unsigned int){return 0;}
  IPAddress remoteIP(){return IPAddress();}
  unsigned short remotePort(){return 0;}
};
