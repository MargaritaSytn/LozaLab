#pragma once

// The local provisioning.h holds real credentials; a fresh clone of the
// repository builds with the empty example instead.
#if __has_include("provisioning.h")
#include "provisioning.h"
#else
#include "provisioning.example.h"
#endif
