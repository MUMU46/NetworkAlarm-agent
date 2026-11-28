# -*- coding: utf-8 -*-
"""
flows/ — 各告警处理流程页面模块的聚合层。

新增告警流程: 在本目录新建 <告警>.py(含 builder + 本模块 PAGES/INDEX_ENTRIES),
并在下方 _MODULES 列表里加一行 import(顺序决定 drawio 页面顺序与告警索引导航顺序)。
详见 skills/otn-alarm-flowchart。
"""
# 顺序 = drawio 页面顺序 = 告警索引导航顺序(勿随意调整)
# guide(说明图例)置最前, 其后 fingerprint(业务类型指纹速查, 2026-08-14 用户拖至索引后) + 症状驱动入口 intr(业务中断/光路中断排查) + errdeg(误码/性能劣化排查) + protect(保护倒换异常排查); public(公共子流程)保持最后
from . import (guide, fingerprint, intr, errdeg, protect, comm, comm_link, env, boardlaser, boardlaser_alarms, clocksync, clocksync_alarms, wav_exc, laser_off, link_down, otu_lof, otu_lom, odu_lof, odu_ais, odu_lom, odu_lck, odu_oci, rs_lof, rs_oof, laser_tf, laser_sd, rlos, link_los, sm_bdi, otu_ais, otrx_absent, osc_ber, osc_int, ferf, sm_tim, otu_ssf, opu_msim, opu_plm, opu_csf, opu_loomfi, flexo_lof, flexo_mm, flexo_rpf, osu_lopb, osu_mm, osu_ais, pm_lom, au_lop, ms_ais, ms_rdi, au_ais, sdh_alarms, csf, fdi, rdi, loc, loc_fault, rem_fault, gfp_csf, gfp_fdi, gfp_rdi, fec_d_sd, fec_c_sd, gfp_lfd, gfp_sd, rs_sd, rs_limit, ms_exc, ms_limit, packet_sd, access_capacity_alarm, comm_alarms, env_alarms, fail, clkin_los, sw_fail, cfg_mismatch, gid_mismatch, aps_mismatch, module_mismatch, sm_bei_es_limit, sm_bip8_sd, sm_bei_sd, pm_bip8_sd, pm_bei_sd, pm_signal, osnr_low, pcs_bip8_sd, pcs_hi_ber, pcs_loaml, eth_alarms, tcmi_bip8_sd, tcmi_bei_sd, ms_sd, pk_los, crc_packet_limit, link_crc_limit, crc_err, env_pub, boardlaser_pub, clocksync_pub, public)

_MODULES = [guide, fingerprint, intr, errdeg, protect, comm, comm_link, env, boardlaser, boardlaser_alarms, clocksync, clocksync_alarms, wav_exc, laser_off, link_down, otu_lof, otu_lom, odu_lof, odu_ais, odu_lom, odu_lck, odu_oci, rs_lof, rs_oof, laser_tf, laser_sd, rlos, link_los, sm_bdi, otu_ais, otrx_absent, osc_ber, osc_int, ferf, sm_tim, otu_ssf, opu_msim, opu_plm, opu_csf, opu_loomfi, flexo_lof, flexo_mm, flexo_rpf, osu_lopb, osu_mm, osu_ais, pm_lom, au_lop, ms_ais, ms_rdi, au_ais, sdh_alarms, csf, fdi, rdi, loc, loc_fault, rem_fault, gfp_csf, gfp_fdi, gfp_rdi, fec_d_sd, fec_c_sd, gfp_lfd, gfp_sd, rs_sd, rs_limit, ms_exc, ms_limit, packet_sd, access_capacity_alarm, comm_alarms, env_alarms, fail, clkin_los, sw_fail, cfg_mismatch, gid_mismatch, aps_mismatch, module_mismatch, sm_bei_es_limit, sm_bip8_sd, sm_bei_sd, pm_bip8_sd, pm_bei_sd, pm_signal, osnr_low, pcs_bip8_sd, pcs_hi_ber, pcs_loaml, eth_alarms, tcmi_bip8_sd, tcmi_bei_sd, ms_sd, pk_los, crc_packet_limit, link_crc_limit, crc_err, env_pub, boardlaser_pub, clocksync_pub, public]

# 聚合所有模块的注册表
PAGES = []          # [(key, 名称, builder函数), ...]
INDEX_ENTRIES = []  # [(显示文字, 目标key, 所在列), ...]
for _m in _MODULES:
    PAGES.extend(_m.PAGES)
    INDEX_ENTRIES.extend(_m.INDEX_ENTRIES)
