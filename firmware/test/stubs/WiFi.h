#pragma once
#include "Arduino.h"
struct WiFiT { bool softAP(const char*, const char*){return true;} };
extern WiFiT WiFi;
