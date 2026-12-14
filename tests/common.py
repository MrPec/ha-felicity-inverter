"""Answers recorded from a Type 80 inverter with one FLA48100 pack, serials replaced."""

from __future__ import annotations

import json
from typing import Any

from custom_components.felicity_inverter.client import RealtimeSnapshot

INVERTER_SERIAL = "000000000000000001"
PACK_SERIAL = "000000000000000002"

INVERTER_RAW = (
    b'{"CommVer":1,"wifiSN":"I000000000000000001","date":"20261214022352",'
    b'"DevSN":"000000000000000001","Type":80,"SubType":13322,"workM":3,"bCStat":0,'
    b'"pFlow":39009,"pFlowE1":0,"warn":4,"fault":0,"lPerc":0,"busVp":3829,"busVn":0,'
    b'"bmsNum":1,"setWifi":2,"BatTem":28,"BMSFlE":1,"cSPri":2,"MACCurr":100,'
    b'"ACin":[[0,null,null],[0,null,null],[0,null,null],[0,0],[0,null,null]],'
    b'"ACout":[[2203,null,null],[1,null,null],[6002,null,null],[0,22,0],[0,null,null]],'
    b'"PV":[[0,0,0],[3,0,0],[0,0,0],[0]],"Temp":[[460,320,350]],'
    b'"Batt":[[51890],[-20],[-108,0]],"Batsoc":[[2400,0,0]],"BMSFlg":1,"BFlgAll":3,'
    b'"SmartS":0,"SPStus":0}'
)
PACK_RAW = (
    b'{"CommVer":1,"wifiSN":"I000000000000000001","version":"2.13",'
    b'"DevSN":"000000000000000002","InvSN":"000000000000000001",'
    b'"date":"20261214022352","Type":112,"ModAddr":1,"BBfault":0,"BBwarn":0,'
    b'"Templist":[[290,285],[0,0],[null],[null]],"BattList":[[51840,null],[-13,null]],'
    b'"BatsocList":[[2400,1000,100000]],"BMaxMin":[[3244,3241],[6,5]],"BMSpara":[[1,2]],'
    b'"Bstate":960,"BLVolCu":[[576,480],[1000,1000]],'
    b'"BatcelList":[[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]],"BtemList":[[0,0,0,0,0,0,0,0]]}'
)
STICK_INFO_RAW = (
    b'{"CommVer":1,"wifiSN":"I000000000000000001","iotType":3,'
    b'"dateTime":"20261214022410","timeZMin":-180,"rssi":-45,"version":"2.13"}'
)


def inverter() -> dict[str, Any]:
    """Return a fresh copy of the decoded inverter answer."""
    return json.loads(INVERTER_RAW)


def pack() -> dict[str, Any]:
    """Return a fresh copy of the decoded battery pack answer."""
    return json.loads(PACK_RAW)


def snapshot(with_pack: bool = True) -> RealtimeSnapshot:
    """Return the realtime answer as the client hands it to the coordinator."""
    return RealtimeSnapshot(
        inverter=inverter(), batteries={PACK_SERIAL: pack()} if with_pack else {}
    )
