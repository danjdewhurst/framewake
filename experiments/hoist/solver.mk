# Invoked by build.sh inside a cache of ../physics3d/jolt/prepare.sh. Both hosts get
# the same solver from the same sources, as one library each.
sources := $(shell find Jolt -name '*.cpp' | LC_ALL=C sort)
flags := -std=c++17 -I. -fno-exceptions -fno-rtti -ffp-contract=off -msse4.2 -DNDEBUG -DJPH_CROSS_PLATFORM_DETERMINISTIC -O3
calls := sol_name sol_open sol_close sol_tick sol_save sol_load sol_asked
em := /work/sdk/emscripten/em++
comma := ,
empty :=
listed = $(subst $(empty) $(empty),$(comma),$(strip $(1)))

all: hoist/solver.so hoist/solver.wasm

hoist/native/%.o: %.cpp
	@mkdir -p $(@D)
	clang++ $(flags) -fPIC -fvisibility=hidden -c $< -o $@
hoist/web/%.o: %.cpp
	@mkdir -p $(@D)
	$(em) $(flags) -msimd128 -c $< -o $@
# The adapter comes from the checkout, so it is always new.
hoist/native/adapter.o: /src/jolt.cpp /src/solver.h
	@mkdir -p $(@D)
	clang++ $(flags) -Wall -Wextra -fPIC -fvisibility=hidden -c $< -o $@
hoist/web/adapter.o: /src/jolt.cpp /src/solver.h
	@mkdir -p $(@D)
	$(em) $(flags) -Wall -Wextra -msimd128 -c $< -o $@

hoist/solver.so: hoist/native/adapter.o $(patsubst %.cpp,hoist/native/%.o,$(sources))
	clang++ -shared -pthread -Wl,--gc-sections -s $^ -o $@
hoist/solver.wasm: hoist/web/adapter.o $(patsubst %.cpp,hoist/web/%.o,$(sources))
	$(em) -O3 $^ --no-entry -sSTANDALONE_WASM -sSTACK_SIZE=2097152 -sINITIAL_MEMORY=33554432 -sALLOW_MEMORY_GROWTH \
	    -sEXPORTED_FUNCTIONS=$(call listed,$(addprefix _,$(calls)) _malloc _free) -o $@
