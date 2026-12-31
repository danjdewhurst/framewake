// Optional offline comparison for codecs.py. Input is its trusted fixture stream.
#include <draco/compression/decode.h>
#include <draco/compression/encode.h>
#include <meshoptimizer.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <iostream>
#include <vector>

using Vertex = std::array<float, 12>;
using Triangle = std::array<Vertex, 3>;
using Bytes = std::vector<unsigned char>;

struct Mesh {
    std::vector<Vertex> vertices;
    std::vector<unsigned> indices;
    Mesh(size_t v, size_t i) : vertices(v), indices(i) {}
};

struct Data {
    size_t vertices, indices;
    Bytes attr, elements;
    draco::EncoderBuffer draco;
};

// Draco may reorder points and faces. Meshopt may rotate a triangle.
// Keep winding, attribute tuples, duplicates and mesh boundaries.
std::vector<Triangle> faces(const Mesh& m) {
    std::vector<Triangle> result;
    for (size_t k = 0; k < m.indices.size(); k += 3) {
        auto a = m.vertices.at(m.indices.at(k));
        auto b = m.vertices.at(m.indices.at(k + 1));
        auto c = m.vertices.at(m.indices.at(k + 2));
        result.push_back(std::min({Triangle{a,b,c}, Triangle{b,c,a}, Triangle{c,a,b}}));
    }
    std::sort(result.begin(), result.end());
    return result;
}

using A = draco::GeometryAttribute;
constexpr A::Type types[] = {A::POSITION, A::NORMAL, A::TEX_COORD, A::GENERIC};
constexpr int widths[] = {3,3,2,4};

void compress(const Mesh& m, Data& d) {
    d.vertices = m.vertices.size();
    d.indices = m.indices.size();
    d.attr.resize(meshopt_encodeVertexBufferBound(d.vertices, sizeof(Vertex)));
    d.elements.resize(meshopt_encodeIndexBufferBound(d.indices, d.vertices));
    auto nv = meshopt_encodeVertexBuffer(d.attr.data(), d.attr.size(), m.vertices.data(), d.vertices, sizeof(Vertex));
    auto ni = meshopt_encodeIndexBuffer(d.elements.data(), d.elements.size(), m.indices.data(), d.indices);
    assert(nv && ni);
    d.attr.resize(nv);
    d.elements.resize(ni);

    draco::Mesh mesh;
    mesh.set_num_points(d.vertices);
    int off = 0;
    for (int i = 0; i < 4; ++i) {
        A attr;
        attr.Init(types[i], nullptr, widths[i], draco::DT_FLOAT32, false, 4 * widths[i], 0);
        auto* dest = mesh.attribute(mesh.AddAttribute(attr, true, d.vertices));
        for (unsigned k = 0; k < d.vertices; ++k)
            dest->SetAttributeValue(draco::AttributeValueIndex(k), m.vertices[k].data() + off);
        off += widths[i];
    }
    for (unsigned i = 0; i < d.indices; i += 3) {
        draco::Mesh::Face f;
        for (int k = 0; k < 3; ++k) f[k] = draco::PointIndex(m.indices[i+k]);
        mesh.AddFace(f);
    }
    draco::Encoder encoder;
    encoder.SetSpeedOptions(5,5);
    auto ok = encoder.EncodeMeshToBuffer(mesh, &d.draco);
    assert(ok.ok());
}

Mesh meshopt(const Data& d) {
    Mesh m(d.vertices, d.indices);
    int v = meshopt_decodeVertexBuffer(m.vertices.data(), d.vertices, sizeof(Vertex), d.attr.data(), d.attr.size());
    int i = meshopt_decodeIndexBuffer(m.indices.data(), d.indices, sizeof(unsigned), d.elements.data(), d.elements.size());
    assert(v == 0 && i == 0);
    return m;
}

Mesh draco_mesh(const Data& d) {
    draco::DecoderBuffer input;
    input.Init(d.draco.data(), d.draco.size());
    draco::Decoder dec;
    auto result = dec.DecodeMeshFromBuffer(&input);
    assert(result.ok());
    const auto& mesh = *result.value();
    Mesh m(mesh.num_points(), 3 * mesh.num_faces());
    int off = 0;
    for (int i = 0; i < 4; ++i) {
        auto* attr = mesh.GetNamedAttribute(types[i]);
        assert(attr && attr->num_components() == widths[i] && attr->data_type() == draco::DT_FLOAT32);
        for (unsigned k = 0; k < mesh.num_points(); ++k)
            attr->GetMappedValue(draco::PointIndex(k), m.vertices[k].data() + off);
        off += widths[i];
    }
    for (unsigned i = 0; i < mesh.num_faces(); ++i)
        for (int k = 0; k < 3; ++k)
            m.indices[3*i+k] = mesh.face(draco::FaceIndex(i))[k].value();
    return m;
}

int main() {
    static_assert(sizeof(Vertex) == 48 && sizeof(unsigned) == 4);
    std::array<Data,6> data;
    std::vector<std::vector<Triangle>> expected;
    size_t raw = 0, a = 0, b = 0;
    for (auto& d : data) {
        unsigned lengths[2] = {};
        std::cin.read(reinterpret_cast<char*>(lengths), sizeof(lengths));
        assert(std::cin && lengths[0] <= 1024 && lengths[1] <= 4096 && lengths[1] % 3 == 0);
        Mesh m(lengths[0], lengths[1]);
        std::cin.read(reinterpret_cast<char*>(m.vertices.data()), lengths[0] * 48);
        std::cin.read(reinterpret_cast<char*>(m.indices.data()), lengths[1] * 4);
        assert(std::cin);
        expected.push_back(faces(m));
        compress(m, d);
        raw += d.vertices * 48 + d.indices * 4;
        a += d.attr.size() + d.elements.size();
        b += d.draco.size();
    }
    assert(std::cin.peek() == EOF);
    std::vector<double> results[2];
    using Clock = std::chrono::steady_clock;
    for (int i = -3; i < 21; ++i) {
        for (int j = 0; j < 2; ++j) {
            int kind = (i + j + 4) % 2;
            std::vector<Mesh> meshes;
            meshes.reserve(data.size());
            auto start = Clock::now();
            for (const auto& d : data) meshes.push_back(kind ? draco_mesh(d) : meshopt(d));
            auto end = Clock::now();
            for (size_t k = 0; k < data.size(); ++k) assert(faces(meshes[k]) == expected[k]);
            if (i >= 0) results[kind].push_back(std::chrono::duration<double, std::micro>(end - start).count());
        }
    }
    std::cout << "Raw " << raw << " bytes\n";
    for (int k = 0; k < 2; ++k) {
        auto& r = results[k];
        std::sort(r.begin(), r.end());
        std::cout << (k ? "Draco " : "Meshopt ") << (k ? b : a)
                  << " bytes, median " << r[10] << " us, p95 " << r[19] << " us\n";
    }
}
