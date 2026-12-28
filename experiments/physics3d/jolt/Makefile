# Invoked inside the cache. Both targets use the same source list.
sources := $(shell find Jolt -name '*.cpp' | LC_ALL=C sort)
objects := $(patsubst %.cpp,$(target)/%.o,$(sources))
flags := -std=c++17 -I. -fno-exceptions -fno-rtti -ffp-contract=off -msse4.2 -DNDEBUG -DJPH_CROSS_PLATFORM_DETERMINISTIC
ifneq ($(filter web%,$(target)),)
AR := /work/sdk/emscripten/emar
CXX := /work/sdk/emscripten/em++
flags += -msimd128
link := -sSINGLE_FILE -sENVIRONMENT=web -sSTACK_SIZE=2097152 -sINITIAL_MEMORY=134217728 -sEXIT_RUNTIME=0
output := $(target)/probe.js
else
CXX := clang++
link := -pthread -L/work/$(target) -lpolicy -Wl,-rpath,/work/$(target)
output := $(target)/probe
header := policy.h
endif
flags += $(opt)

all: $(output)

$(target)/%.o: %.cpp
	@mkdir -p $(@D)
	$(CXX) $(flags) -c $< -o $@

$(target)/libJolt.a: $(objects)
	$(AR) rcs $@ $^

$(output): /src/probe.cpp $(target)/libJolt.a /src/Makefile $(header)
	$(CXX) $(flags) -Wall -Wextra $(filter %.cpp %.a,$^) $(link) -o $@
