#ifndef PREFETCHER_AGENT_PGO_DELTA_H
#define PREFETCHER_AGENT_PGO_DELTA_H

#include <array>
#include <cstdint>
#include <optional>

#include "address.h"
#include "champsim.h"
#include "modules.h"

struct agent_pgo_delta : public champsim::modules::prefetcher {
  struct tracker_entry {
    champsim::address ip{};
    champsim::block_number last_block{};
    champsim::block_number::difference_type delta = 0;
    uint8_t confidence = 0;
  };

  struct lookahead_entry {
    champsim::block_number block{};
    champsim::block_number::difference_type delta = 0;
    uint8_t degree = 0;
  };

  constexpr static std::size_t TABLE_ENTRIES = 512;
  constexpr static uint8_t MAX_CONFIDENCE = 7;
  constexpr static uint8_t CONFIDENCE_THRESHOLD = 1;
  constexpr static uint8_t MAX_DEGREE = 8;

  std::array<tracker_entry, TABLE_ENTRIES> table{};
  std::optional<lookahead_entry> active_lookahead;

  using champsim::modules::prefetcher::prefetcher;

  void prefetcher_initialize();
  uint32_t prefetcher_cache_operate(champsim::address addr, champsim::address ip, uint8_t cache_hit, bool useful_prefetch, access_type type,
                                    uint32_t metadata_in);
  uint32_t prefetcher_cache_fill(champsim::address addr, long set, long way, uint8_t prefetch, champsim::address evicted_addr, uint32_t metadata_in);
  void prefetcher_cycle_operate();
  void prefetcher_final_stats();

private:
  static std::size_t index_for(champsim::address ip);
};

#endif
