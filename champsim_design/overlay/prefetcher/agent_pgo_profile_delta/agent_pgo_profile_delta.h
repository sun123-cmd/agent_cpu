#ifndef PREFETCHER_AGENT_PGO_PROFILE_DELTA_H
#define PREFETCHER_AGENT_PGO_PROFILE_DELTA_H

#include <array>
#include <cstdint>
#include <optional>

#include "address.h"
#include "champsim.h"
#include "modules.h"

struct agent_pgo_profile_delta : public champsim::modules::prefetcher {
  struct profile_entry {
    uint64_t ip = 0;
    champsim::block_number::difference_type delta = 0;
    uint8_t degree = 0;
  };

  struct lookahead_entry {
    champsim::block_number block{};
    champsim::block_number::difference_type delta = 0;
    uint8_t degree = 0;
  };

  constexpr static uint8_t MAX_DEGREE = 8;
#include "generated_profile.inc"

  std::optional<lookahead_entry> active_lookahead;

  using champsim::modules::prefetcher::prefetcher;

  void prefetcher_initialize();
  uint32_t prefetcher_cache_operate(champsim::address addr, champsim::address ip, uint8_t cache_hit, bool useful_prefetch, access_type type,
                                    uint32_t metadata_in);
  uint32_t prefetcher_cache_fill(champsim::address addr, long set, long way, uint8_t prefetch, champsim::address evicted_addr, uint32_t metadata_in);
  void prefetcher_cycle_operate();
  void prefetcher_final_stats();

private:
  static std::optional<profile_entry> lookup_profile(champsim::address ip);
};

#endif
