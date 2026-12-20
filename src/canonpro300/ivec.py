# SPDX-License-Identifier: GPL-2.0-or-later
"""Canon IVEC protocol support for the imagePROGRAF PRO-300.

Everything here was established from the printer itself and from Canon's own
Linux driver (cnijfilter2 6.81, see docs/PROTOCOL.md):

* Print and maintenance jobs are a stream of IVEC XML commands, written back
  to back with no framing, sent raw over TCP 9100.  A SendData command is
  followed immediately by ``datasize`` bytes of page data (PWG raster).
* The control channel is HTTP on port 80 ("CHMP"): POST an IVEC command to
  /canon/ij/command2/port1, then GET the same URL on the same keep-alive
  connection to read the response.

This module has no dependencies outside the Python standard library so the
CUPS backend and the maintenance tool can use it on any distribution.
"""

from __future__ import annotations

import re
import socket
import time
import uuid as uuidlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

NS_IVEC = "http://www.canon.com/ns/cmd/2008/07/common/"
NS_VCN = "http://www.canon.com/ns/cmd/2008/07/canon/"
NS = {"ivec": NS_IVEC, "vcn": NS_VCN}

CHMP_PORT = 80
CHMP_CONTROL = "/canon/ij/command2/port1"
RAW_PORT = 9100

# Job ID Canon's driver uses for protocol-2 (IVEC) printers.
JOB_ID = "00000002"

XML_HEAD = '<?xml version="1.0" encoding="utf-8" ?>'


def _cmd(operation: str, servicetype: str, body: str, vcn: bool = True) -> bytes:
    ns = f' xmlns:ivec="{NS_IVEC}"'
    if vcn:
        ns += f' xmlns:vcn="{NS_VCN}"'
    return (
        f"{XML_HEAD}<cmd{ns}><ivec:contents><ivec:operation>{operation}</ivec:operation>"
        f'<ivec:param_set servicetype="{servicetype}">{body}</ivec:param_set>'
        f"</ivec:contents></cmd>"
    ).encode("utf-8")


def _el(name: str, value) -> str:
    return f"<{name}>{escape(str(value))}</{name}>"


# ---------------------------------------------------------------------------
# Command builders (byte-for-byte the shapes Canon's library emits)
# ---------------------------------------------------------------------------

def start_job(job_description: str | None = None, servicetype: str = "print",
              job_id: str = JOB_ID, host_environment: str = "linux") -> bytes:
    """StartJob as CNCL_MakeCommand_StartJob3 builds it (variant with forcepmdetection)."""
    desc = job_description or str(uuidlib.uuid4())
    body = (
        _el("ivec:jobID", job_id) + _el("ivec:bidi", "0")
        + "<vcn:forcepmdetection>OFF</vcn:forcepmdetection>"
        + "<ivec:jobname/><ivec:username/><ivec:computername/>"
        + f"<ivec:job_description><![CDATA[{desc}]]></ivec:job_description>"
        + _el("vcn:host_environment", host_environment)
    )
    return _cmd("StartJob", servicetype, body)


def set_job_configuration(job_id: str = JOB_ID, when: time.struct_time | None = None,
                          servicetype: str = "print") -> bytes:
    t = when or time.localtime()
    stamp = time.strftime("%Y%m%d%H%M%S", t)
    body = _el("ivec:jobID", job_id)
    if servicetype == "print":
        body += _el("ivec:mismatch_mode", "none")
    body += _el("ivec:datetime", stamp)
    return _cmd("SetJobConfiguration", servicetype, body, vcn=(servicetype == "maintenance"))


@dataclass
class PrintSettings:
    """Settings for SetConfiguration.  Element names follow the printer's capability."""

    papersize: str = "na_letter_8.5x11in"
    papertype: str = "stationery"           # base type, or custom-media-type-canon-custom
    custom_papertype: str | None = None     # Canon media UUID when papertype is custom
    borderless: bool = False
    borderless_extension: int | None = None  # 0..3, how far a borderless image overhangs
    inputbin: str = "auto"                   # auto, inputbin_p1 (rear tray), _p2 (manual), _p3 (disc)
    colormode: str = "color"                 # color, monochrome, warmblack, coldblack
    color_intent: str | None = None          # none / pro (colour), mono (black and white)
    printquality: str | None = None          # Canon quality level: 2 (high), 3 (standard), 4 (draft)
    color_adjustment: dict = field(default_factory=dict)  # cyan, magenta, yellow, brightness, contrast, tone_x, tone_y
    papergap: str | None = None              # auto, wide
    drying_time: str | None = None           # auto, none, 30sec, 1min, 3min, 5min
    clearcoat: str | None = None             # Chroma Optimizer: auto, all
    print_keep_black: bool | None = None
    print_use: str | None = None             # photo, document
    imagecorrection: str | None = None       # auto, ON, OFF
    grayscale_through: bool | None = None

    def body(self, job_id: str = JOB_ID) -> str:
        onoff = lambda b: "ON" if b else "OFF"
        out = [_el("ivec:jobID", job_id), _el("ivec:papersize", self.papersize),
               _el("ivec:papertype", self.papertype)]
        if self.custom_papertype:
            out.append(_el("ivec:custom_papertype", self.custom_papertype))
        out.append(_el("ivec:borderlessprint", onoff(self.borderless)))
        out.append(_el("ivec:printcolormode", self.colormode))
        if self.color_intent:
            out.append(_el("ivec:printcolormode_intent", self.color_intent))
        if self.printquality:
            out.append(_el("ivec:printquality", self.printquality))
        out.append(_el("ivec:inputbin", self.inputbin))
        if self.borderless and self.borderless_extension is not None:
            out.append(_el("ivec:borderlessextension", self.borderless_extension))
        if self.color_adjustment:
            items = "".join(
                f'<ivec:color_adjustment_item name="{k}">{int(v)}</ivec:color_adjustment_item>'
                for k, v in self.color_adjustment.items())
            out.append(f"<ivec:color_adjustment>{items}</ivec:color_adjustment>")
        if self.papergap:
            out.append(_el("ivec:papergap", self.papergap))
        if self.drying_time:
            out.append(_el("ivec:dryingtime_between_pages", self.drying_time))
        if self.clearcoat:
            out.append(_el("ivec:clearcoat", self.clearcoat))
        if self.grayscale_through is not None:
            out.append(_el("ivec:grayscale_through_mode", onoff(self.grayscale_through)))
        if self.print_keep_black is not None:
            out.append(_el("vcn:print_keep_black", onoff(self.print_keep_black)))
        if self.print_use:
            out.append(_el("vcn:print_use", self.print_use))
        if self.imagecorrection:
            out.append(_el("vcn:imagecorrection", self.imagecorrection))
        return "".join(out)


def set_configuration(settings: PrintSettings, job_id: str = JOB_ID) -> bytes:
    return _cmd("SetConfiguration", "print", settings.body(job_id))


def set_page_configuration(next_page: bool, job_id: str = JOB_ID,
                           printpreparation: str | None = None) -> bytes:
    body = _el("ivec:jobID", job_id) + _el("vcn:ijoperation", "SetPageConfiguration")
    body += _el("vcn:nextpage", "ON" if next_page else "OFF")
    if printpreparation:
        body += _el("vcn:printpreparation", printpreparation)
    return _cmd("VendorCmd", "print", body)


def send_data_pwg(datasize: int, job_id: str = JOB_ID) -> bytes:
    body = _el("ivec:jobID", job_id) + _el("ivec:format", "PWGRaster") + _el("ivec:datasize", datasize)
    return _cmd("SendData", "print", body, vcn=False)


def end_job(servicetype: str = "print", job_id: str = JOB_ID) -> bytes:
    return _cmd("EndJob", servicetype, _el("ivec:jobID", job_id), vcn=False)


def cancel_job(servicetype: str = "print", job_id: str = JOB_ID) -> bytes:
    return _cmd("CancelJob", servicetype, _el("ivec:jobID", job_id), vcn=False)


# --- maintenance -----------------------------------------------------------

def cleaning(kind: str = "regular", inkgroup: str = "all", job_id: str = JOB_ID) -> bytes:
    """kind: regular or deep; inkgroup: all, group1, group2 (see maintenance capability)."""
    body = _el("ivec:inkgroup", inkgroup) + _el("ivec:type", kind) + _el("ivec:jobID", job_id)
    return _cmd("Cleaning", "maintenance", body, vcn=False)


def test_print(kind: str = "nozzle_check", job_id: str = JOB_ID, inputbin: str | None = None,
               papersize: str | None = None, papertype: str | None = None) -> bytes:
    body = _el("ivec:type", kind) + _el("ivec:jobID", job_id)
    if inputbin:
        body += _el("ivec:inputbin", inputbin)
    if papersize:
        body += _el("ivec:papersize", papersize)
    if papertype:
        body += _el("ivec:papertype", papertype)
    return _cmd("TestPrint", "maintenance", body, vcn=False)


def maintenance_job(*commands: bytes, job_description: str | None = None) -> bytes:
    """A complete maintenance job for the raw channel."""
    return (start_job(job_description, servicetype="maintenance")
            + set_job_configuration(servicetype="maintenance")
            + b"".join(commands) + end_job("maintenance"))


def get_status(servicetype: str = "print") -> bytes:
    return _cmd("GetStatus", servicetype, "", vcn=False)


def get_capability(servicetype: str = "print", fmt: str | None = None) -> bytes:
    body = _el("ivec:format", fmt) if fmt else ""
    return _cmd("GetCapability", servicetype, body, vcn=False)


# ---------------------------------------------------------------------------
# CHMP control channel
# ---------------------------------------------------------------------------

class ChmpError(RuntimeError):
    pass


class Chmp:
    """IVEC over HTTP: POST a command, then GET the response on the same connection."""

    def __init__(self, host: str, port: int = CHMP_PORT, path: str = CHMP_CONTROL,
                 timeout: float = 15.0):
        self.host, self.port, self.path, self.timeout = host, port, path, timeout
        self.sock: socket.socket | None = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def connect(self):
        self.close()
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _headers(self, method: str, length: int | None) -> bytes:
        h = [f"{method} {self.path} HTTP/1.1", f"Host: {self.host}", "X-CHMP-Version: 1.0.0",
             "Connection: Keep-Alive", f"X-CHMP-Timeout: {int(self.timeout)}"]
        if length is not None:
            h += ["Content-Type: application/octet-stream", f"Content-Length: {length}"]
        return ("\r\n".join(h) + "\r\n\r\n").encode()

    def _read_response(self) -> tuple[int, bytes]:
        assert self.sock
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ChmpError("connection closed while reading headers")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        lines = head.decode("latin1").split("\r\n")
        code = int(lines[0].split()[1])
        hdrs = {k.strip().lower(): v.strip() for k, v in
                (l.split(":", 1) for l in lines[1:] if ":" in l)}
        if hdrs.get("transfer-encoding", "").lower() == "chunked":
            body = b""
            while True:
                while b"\r\n" not in rest:
                    rest += self._recv_more()
                size_line, rest = rest.split(b"\r\n", 1)
                size = int(size_line.split(b";")[0], 16)
                if size == 0:
                    break
                while len(rest) < size + 2:
                    rest += self._recv_more()
                body += rest[:size]
                rest = rest[size + 2:]
            return code, body
        length = int(hdrs.get("content-length", "0") or 0)
        while len(rest) < length:
            rest += self._recv_more()
        return code, rest[:length]

    def _recv_more(self) -> bytes:
        assert self.sock
        d = self.sock.recv(65536)
        if not d:
            raise ChmpError("connection closed mid-body")
        return d

    def command(self, xml: bytes) -> "Response":
        if not self.sock:
            self.connect()
        assert self.sock
        self.sock.sendall(self._headers("POST", len(xml)) + xml)
        code, _ = self._read_response()
        if code != 200:
            raise ChmpError(f"POST returned HTTP {code}")
        for _ in range(20):
            self.sock.sendall(self._headers("GET", None))
            code, body = self._read_response()
            if code == 200 and body:
                return Response.parse(body)
            time.sleep(0.25)
        raise ChmpError("no response from printer")


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@dataclass
class Response:
    operation: str
    servicetype: str
    response: str
    detail: str
    root: ET.Element
    raw: bytes

    @classmethod
    def parse(cls, raw: bytes) -> "Response":
        text = raw[raw.find(b"<?xml"):] if b"<?xml" in raw else raw
        root = ET.fromstring(text)
        op = root.findtext("ivec:contents/ivec:operation", "", NS)
        ps = root.find("ivec:contents/ivec:param_set", NS)
        st = ps.get("servicetype", "") if ps is not None else ""
        return cls(op, st, root.findtext(".//ivec:response", "", NS),
                   root.findtext(".//ivec:response_detail", "", NS) or "", root, raw)

    @property
    def ok(self) -> bool:
        return self.response == "OK"

    def text(self, path: str, default: str = "") -> str:
        return self.root.findtext(".//" + path, default, NS)


@dataclass
class Ink:
    color: str
    model: str
    level: int
    icon: str


@dataclass
class Status:
    status: str
    detail: str
    support_code: str
    inks: list
    current_paper: dict
    jobs: list

    @classmethod
    def from_response(cls, r: Response) -> "Status":
        inks = []
        for ink in r.root.iter(f"{{{NS_IVEC}}}ink"):
            inks.append(Ink(ink.findtext("ivec:color", "", NS), ink.findtext("ivec:model", "", NS),
                            int(ink.findtext("ivec:level", "-1", NS) or -1),
                            ink.findtext("ivec:icon", "", NS)))
        paper = {}
        for tag in ("currentpapertype", "current_custom_papertype", "currentpapersize"):
            for el in r.root.iter(f"{{{NS_IVEC}}}{tag}"):
                paper.setdefault(el.get("physicalinputbin", "?"), {})[tag] = (el.text or "").strip()
        jobs = []
        for ji in r.root.iter(f"{{{NS_IVEC}}}jobinfo"):
            jobs.append({_local(c.tag): (c.text or "").strip() for c in ji.iter() if c is not ji})
        return cls(r.text("ivec:status"), r.text("ivec:status_detail"),
                   r.text("ivec:current_support_code"), inks, paper, jobs)


# Canon marker names in the order the printer reports them, with display names.
INK_NAMES = {
    "MBK": "Matte Black", "PBK": "Photo Black", "GY": "Gray", "C": "Cyan", "PC": "Photo Cyan",
    "Y": "Yellow", "PM": "Photo Magenta", "R": "Red", "CO": "Chroma Optimizer", "M": "Magenta",
}


def split_device_uri(uri: str) -> tuple[str, dict]:
    """canonpro300://host[:port][?opts] -> (host, opts)."""
    m = re.match(r"^[a-z0-9]+://([^/?]+)(?:/[^?]*)?(?:\?(.*))?$", uri)
    if not m:
        raise ValueError(f"bad device URI: {uri}")
    opts = dict(p.split("=", 1) for p in (m.group(2) or "").split("&") if "=" in p)
    return m.group(1), opts
