#pragma once
#include <cstddef>
struct Preferences {
  bool begin(const char*, bool){return true;}
  size_t putBytes(const char*, const void*, size_t n){return n;}
  size_t getBytes(const char*, void* d, size_t n){return n;}
};
