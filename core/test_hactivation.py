"""rootfs.activation 的 hactivation 分支：只有 devices/<机型>.py 开了 "hactivation" 才把 mobileactivationd 改成恒激活。"""
import unittest

from patches.lib.userland import macho_patch
from patches.shared.rootfs import activation
from patches.system.ios15.rootfs.activation import Activation


class Hactivation(unittest.TestCase):
    def test_ios15_site_offset(self):
        # 19H422 的 mobileactivationd：hactivation_enabled 常函数在 0x15fd8
        self.assertEqual(Activation.site.hactivation, 0x15fd8)

    def test_edit_bytes(self):
        # 开头 stp x20,x19 / stp x29,x30 → mov w0,#1 / ret
        data = bytearray(0x16000)
        off = Activation.site.hactivation
        data[off:off + 8] = bytes.fromhex("f44fbea9fd7b01a9")
        macho_patch.edit(data, ((off, 0xa9be4ff4, 0x52800020), (off + 4, 0xa9017bfd, 0xd65f03c0)), "t")
        self.assertEqual(data[off:off + 8].hex(), "20008052c0035fd6")

    def test_requires_offset(self):
        # 开了 hactivate 但这个版本没填偏移就报错，不会悄悄不改
        import hashlib
        src = bytes(0x200)
        site = activation.Site(hashlib.sha256(src).hexdigest(), 0, 0, (), hactivation=0)
        with self.assertRaisesRegex(ValueError, "hactivation"):
            activation.patch_data(src, site, hactivate=True)

    def test_device_opt_in(self):
        # 只有 iPod touch 6 打开；激活补丁按 hw(ctx)（= ctx.t["device"]）里的这个开关决定改不改
        from core import target
        self.assertIs(target.device("n102").get("hactivation"), True)
        self.assertIsNone(target.device("n56").get("hactivation"))


if __name__ == "__main__":
    unittest.main()
