#include "agent_pgo_delta.h"

#include <algorithm>
#include <iostream>

#include "cache.h"

void agent_pgo_delta::prefetcher_initialize()
{
  std::cout << "AgentPGO Delta Prefetcher: table_entries=" << TABLE_ENTRIES << " max_degree=" << static_cast<int>(MAX_DEGREE)
            << " confidence_threshold=" << static_cast<int>(CONFIDENCE_THRESHOLD) << '\n';
}

std::size_t agent_pgo_delta::index_for(champsim::address ip)
{
  auto raw_ip = ip.to<uint64_t>();
  return ((raw_ip >> 2) ^ (raw_ip >> 11) ^ (raw_ip >> 19)) % TABLE_ENTRIES;
}

uint32_t agent_pgo_delta::prefetcher_cache_operate(champsim::address addr, champsim::address ip, uint8_t cache_hit, bool useful_prefetch,
                                                   access_type type, uint32_t metadata_in)
{
  (void)cache_hit;
  (void)useful_prefetch;
  (void)type;

  champsim::block_number block{addr};
  auto& entry = table[index_for(ip)];

  if (entry.ip == ip) {
    auto observed_delta = champsim::offset(entry.last_block, block);

    if (observed_delta != 0 && observed_delta == entry.delta) {
      entry.confidence = std::min<uint8_t>(MAX_CONFIDENCE, entry.confidence + 1);
    } else {
      entry.delta = observed_delta;
      entry.confidence = 0;
    }

    if (entry.confidence >= CONFIDENCE_THRESHOLD && entry.delta != 0) {
      active_lookahead = lookahead_entry{block, entry.delta, MAX_DEGREE};
    }
  } else {
    entry = tracker_entry{ip, block, 0, 0};
  }

  entry.last_block = block;
  return metadata_in;
}

void agent_pgo_delta::prefetcher_cycle_operate()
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

uint32_t agent_pgo_delta::prefetcher_cache_fill(champsim::address addr, long set, long way, uint8_t prefetch, champsim::address evicted_addr,
                                                uint32_t metadata_in)
{
  (void)addr;
  (void)set;
  (void)way;
  (void)prefetch;
  (void)evicted_addr;
  return metadata_in;
}

void agent_pgo_delta::prefetcher_final_stats() {}
