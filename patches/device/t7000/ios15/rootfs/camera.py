"""15 的相机除了能力表，还要查 AVGestalt 的机型表（_devices），里面没有 N56 / N61：相机 App 只剩前置，也不能录像。
借 N66 那一项：名字换成本机，能力改成 A8 / 800 万像素实际有的（iPhone 6 与 6 Plus 相同）。
"""
from patches.device.t7000.rootfs import camera
from patches.lib.model import device_model

_N66, _MAX = 0x1a387a870, (2**63 - 1).to_bytes(8, "little")
AVGESTALT = (
    (_N66 + 0x02, b"\1", b"\0"),                                    # CameraFrontFlashCapability
    (_N66 + 0x14, b"\1", b"\0"),                                    # FrontFacingCameraAutoHDRCapability
    (_N66 + 0x17, b"\1", b"\0"),                                    # FrontFacingCameraHDRCapability
    (_N66 + 0x23, b"\1", b"\0"),                                    # PipelinedStillImageProcessingCapability
    (_N66 + 0x32, b"\1", b"\0"),                                    # SphereCapability
    (_N66 + 0x33, b"\1", b"\0"),                                    # SupportsIrisCapture
    (_N66 + 0xa0, (120).to_bytes(8, "little"), _MAX),               # RearFacingCameraHFRVideoCapture1080pMaxFPS
    (_N66 + 0xc8, (30).to_bytes(8, "little"), _MAX),                # RearFacingCameraVideoCapture4kMaxFPS
)


class Camera(camera.Camera):
    id = "rootfs.camera"

    def cache_edits(self, ctx, cache):
        # _devices 名字只有 8 字节。N56 / N61 写成 "N56-N66m"；N102 多一位，"N102-N66m" 放不下（apply 会按原长截断），
        # 改写成本机名本身、后面补 \0
        name = f"{device_model(ctx)}-N66m".encode()
        if len(name) > len(b"N66-N66m"):
            name = device_model(ctx).encode().ljust(len(b"N66-N66m"), b"\0")
        return ((0x1a3888b19, b"N66-N66m", name), *AVGESTALT)       # _devices 名字
