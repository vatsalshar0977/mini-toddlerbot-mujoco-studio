#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Preferences.h>
SerialT Serial;
TwoWire Wire;
WiFiT WiFi;
EspT ESP;
#include "main.cpp"
int main(){ setup(); for (int i = 0; i < 3; ++i) loop(); return 0; }
