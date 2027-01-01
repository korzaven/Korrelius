"""A8 iPhone 的相机能力表：原机 12.5.8 的 AVCaptureSession.plist 转成 14 起 CMCapture 读取的形式。

不能用 6s 系的表替代：那是 A9 / H8 的。12.5.8 的表已经带三个 MultiStream 字典（设备格式、ISP 流格式、预设，支持命名别名），
同版本的 6s 系文件从 13.7 到 14.8 也只有设备一级的键变了（focusModes 等能力列表删掉，后置镜头多出 hasAutoFocus），
所以这里只补 hasAutoFocus，其余原样保留，并核对各表之间的引用。
"""
import plistlib
from xml.parsers.expat import ExpatError

SOURCE = "System/Library/Frameworks/MediaToolbox.framework/{}"
DEST = "System/Library/PrivateFrameworks/CMCapture.framework/{}"
FILENAMES = ("AVCaptureSession.plist", "CameraSetup.plist")
AUTO_FOCUS_MODES = (1, 2)
TABLES = ("AVCaptureDeviceFormats", "FigCaptureStreamFormats", "AVCaptureSessionPresets")


def _plist(raw, name):
    try:
        result = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ValueError, TypeError, OverflowError, ExpatError) as exc:
        raise ValueError(f"{name}: invalid plist") from exc
    if not isinstance(result, dict):
        raise ValueError(f"{name}: the top level must be dictionary")
    return result


def _resolve(table, name, label):
    """表内 string 是别名，不是坏数据；保持原表不展开，只检查引用和环。"""
    seen = set()
    while True:
        if name in seen:
            raise ValueError(f"{label}: alias cycle {name}")
        seen.add(name)
        if name not in table:
            raise ValueError(f"{label}: references a nonexistent table entry {name}")
        value = table[name]
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            raise ValueError(f"{label}: {name} must be dictionary or string alias")
        name = value


def _positive(value):
    return type(value) in (int, float) and 0 < value < float("inf")


def _multistream(camera):
    label = camera.get("uniqueID", camera.get("position", "camera"))
    stream = camera.get("MultiStream")
    if not isinstance(stream, dict):
        raise ValueError(f"{label}: no MultiStream format table dictionary")
    for name in TABLES:
        table = stream.get(name)
        if not isinstance(table, dict) or not table or not (table.keys() - {"Common"}):
            raise ValueError(f"{label}: MultiStream.{name} must be a non-empty name table")
        if "Common" in table and not isinstance(table["Common"], dict):
            raise ValueError(f"{label}: {name}.Common must be dictionary")
        for key in table:
            _resolve(table, key, f"{label}.{name}")
    formats, streams, presets = (stream[name] for name in TABLES)
    for name in streams.keys() - {"Common"}:
        value = dict(streams.get("Common", {}), **_resolve(streams, name, label))
        if not all(_positive(value.get(k)) for k in ("SensorWidth", "SensorHeight")):
            raise ValueError(f"{label}: stream format {name} missing a valid sensor size")
    for name in formats.keys() - {"Common"}:
        value = dict(formats.get("Common", {}), **_resolve(formats, name, label))
        ref = value.get("CaptureStreamFormat")
        if not isinstance(ref, str):
            raise ValueError(f"{label}: device format {name} missing CaptureStreamFormat")
        _resolve(streams, ref, label)
        if not all(_positive(value.get(k)) for k in ("Width", "Height")):
            raise ValueError(f"{label}: device format {name} missing a valid size")
    for name in presets.keys() - {"Common"}:
        value = dict(presets.get("Common", {}), **_resolve(presets, name, label))
        ref = value.get("DeviceFormat")
        if not isinstance(ref, str):
            raise ValueError(f"{label}: preset {name} missing DeviceFormat")
        _resolve(formats, ref, label)
        low, high = value.get("MinFrameRate"), value.get("MaxFrameRate")
        if not _positive(low) or not _positive(high) or low > high:
            raise ValueError(f"{label}: preset {name} the frame-rate range is invalid")
    return stream


def _cameras(config):
    devices = config.get("AVCaptureDevices")
    if not isinstance(devices, list) or not all(isinstance(d, dict) for d in devices):
        raise ValueError("AVCaptureDevices must be a device dictionary array")
    cameras = [d for d in devices if d.get("mediaType") == "vide"]
    if not cameras:
        raise ValueError("AVCaptureSession.plist has no video device inside")
    for camera in cameras:
        _multistream(camera)
        label = camera.get("uniqueID", camera.get("position", "camera"))
        modes = camera.get("focusModes", [])
        if not isinstance(modes, list) or not all(type(m) is int for m in modes):
            raise ValueError(f"{label}: focusModes must be an integer array")
        if "hasAutoFocus" in camera and type(camera["hasAutoFocus"]) is not bool:
            raise ValueError(f"{label}: hasAutoFocus must be boolean")
        if "UseMultiStream" in camera and camera["UseMultiStream"] is not True:
            raise ValueError(f"{label}: native config not enabled MultiStream")
    return cameras


def convert(raw):
    """保留格式、帧率、预设与编码表，按原生对焦模式补 hasAutoFocus。"""
    config = _plist(raw, FILENAMES[0])
    for camera in _cameras(config):
        if any(mode in AUTO_FOCUS_MODES for mode in camera.get("focusModes", ())):
            camera["hasAutoFocus"] = True
    return plistlib.dumps(config, fmt=plistlib.FMT_BINARY)
