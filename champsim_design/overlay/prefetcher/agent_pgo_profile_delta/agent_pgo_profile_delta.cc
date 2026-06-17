#include "agent_pgo_profile_delta.h"

#include <iostream>

#include "cache.h"

void agent_pgo_profile_delta::prefetcher_initialize()
{
  std::cout << "AgentPGO Profile Delta Prefetcher: profile_entries=" << PROFILE.size();
  if (!PROFILE.empty()) {
    std::cout << " first_hot_ip=0x" << std::hex << PROFILE.front().ip << std::dec;
  }
  std::cout << " max_degree=" << static_cast<int>(MAX_DEGREE) << '\n';
}

std::optional<agent_pgo_profile_delta::profile_entry> agent_pgo_profile_delta::lookup_profile(champsim::address ip)
{
  const auto raw_ip = ip.to<uint64_t>();
  for (const auto& entry : PROFILE) {
    if (entry.ip == raw_ip) {
      return entry;
    }
  }
  return std::nullopt;
}

uint32_t agent_pgo_profile_delta::prefetcher_cache_operate(champsim::address addr, champsim::address ip, uint8_t cache_hit, bool useful_prefetch,
                                                           access_type type, uint32_t metadata_in)
{
  (void)cache_hit;
  (void)useful_prefetch;
  (void)type;

  auto profile = lookup_profile(ip);
  if (profile.has_value()) {
    active_lookahead = lookahead_entry{champsim::block_number{addr}, profile->delta, profile->degree};
  }

  return metadata_in;
}

void agent_pgo_profile_delta::prefetcher_cycle_operate()
{
  if (!active_lookahead.has_value()) {
    return;
  }

  auto [block, delta, degree] = active_lookahead.value();
  if (degree == 0) {
    active_lookahead.reset();
    return;
  }

  champsim::block_number pf_block{block + delta};
  champsim::address pf_addr{pf_block};
  champsim::address old_addr{block};

  if (!intern_->virtual_prefetch && champsim::page_number{pf_addr} != champsim::page_number{old_addr}) {
    active_lookahead.reset();
    return;
  }

  if (intern_->get_mshr_occupancy_ratio() >= 0.5) {
    return;
  }

  if (prefetch_line(pf_addr, true, 0)) {
    active_lookahead = lookahead_entry{pf_block, delta, static_cast<uint8_t>(degree - 1)};
  }
}

uint32_t agent_pgo_profile_delta::prefetcher_cache_fill(champsim::address addr, long set, long way, uint8_t prefetch, champsim::address evicted_addr,
                                                        uint32_t metadata_in)
{
  (void)addr;
  (void)set;
  (void)way;
  (void)prefetch;
  (void)evicted_addr;
  return metadata_in;
}

void agent_pgo_profile_delta::prefetcher_final_stats() {}
