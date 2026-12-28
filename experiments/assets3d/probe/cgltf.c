// Trusted local benchmark only. No file callbacks or loading of external buffers.
#define CGLTF_IMPLEMENTATION
#include <cgltf.h>
#include <stdint.h>

struct counts { size_t calls, bytes; };

static void *reserve(void *user, cgltf_size size) {
    struct counts *counts = user;
    counts->calls++;
    counts->bytes += size;
    return malloc(size);
}

static void release(void *user, void *ptr) {
    (void)user;
    free(ptr);
}

int probe_glb(const uint8_t *bytes, size_t length, struct counts *counts) {
    cgltf_options options = {0};
    options.memory.alloc_func = reserve;
    options.memory.free_func = release;
    options.memory.user_data = counts;
    cgltf_data *data = NULL;
    int sum = -1;
    if (cgltf_parse(&options, bytes, length, &data) != cgltf_result_success) return -1;
    if (data->buffers_count == 1 && !data->buffers[0].uri && data->bin &&
        cgltf_load_buffers(&options, data, NULL) == cgltf_result_success &&
        cgltf_validate(data) == cgltf_result_success) {
        sum = 0;
        for (size_t m = 0; m < data->meshes_count; ++m) {
            const cgltf_accessor *a = data->meshes[m].primitives[0].indices;
            for (size_t i = 0; i < a->count; ++i) sum += (int)cgltf_accessor_read_index(a,i);
        }
    }
    cgltf_free(data);
    return sum;
}
