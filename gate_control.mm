// Host-only negative controls for projection-checks.patch. Include the actual test implementation.
#define main projection_test_entry
#include "dev/tests/engine/gguf_projection_test.mm"
#undef main

int main() {
  constexpr uint32_t columns = 4;
  constexpr size_t count = kLaneRows * columns;
  Outcome many{}, one{};
  many.output.resize(2 * count, 42);
  one.output.resize(count, 42);
  checkLane(many, one, 1, columns, "no gate");
  many.gate.resize(2 * count, 11);
  one.gate.resize(count, 11);
  many.gate[0] = 12;
  checkLane(many, one, 1, columns, "other lane");
  if (failures != 0) return 1;
  many.gate.back() = 12;
  checkLane(many, one, 1, columns, "injected gate error");
  if (failures != 1) return 2;
  many.gate.back() = 11;
  many.output[count] = 43;
  checkLane(many, one, 1, columns, "injected output error");
  if (failures != 2) return 3;
  const auto formats = tileFormats(LinearTile::GgufMatrix);
  const auto i = std::find(formats.begin(), formats.end(), Q2K) - formats.begin();
  if (i == long(formats.size()) || formats[(i + 3) % formats.size()] != IQ2XS) return 4;
  Tensor uniform{};
  uniform.segment.formatId = Q4K;
  uniform.segment.codes = QuantizedSegment::Codes::Uniform;
  if (std::string(fmtName(uniform.segment.kernelFormat())) != "q4ku") return 5;
  std::cout << "PASS both deliberate errors detected, both controls clean, IQ2_XS/Q2_K and Q4KU verified\n";
}
