"""rootfs.set_roles：只有原机那一对卷带 role；macOS 装在哪都写；容器里没有 System role（原机卷不带 role）时写给装上的这一对。"""
import unittest
from types import SimpleNamespace
from unittest import mock

from patches.shared.rootfs import set_roles


class SetRoles(unittest.TestCase):
    def roles(self, system, data, holder=1, **volumes):
        apfs = mock.Mock()
        apfs.slice_by_role.return_value = holder         # 现在带 System role 的卷号；None 表示容器里没有
        ctx = SimpleNamespace(t={"volumes": volumes, "mounts": {"system_b": system, "data_b": data}}, installation=mock.Mock())
        with mock.patch.object(set_roles, "Apfs", return_value=apfs):
            set_roles.RootfsSetRoles().apply(ctx)
        changes, = apfs.update_superblocks.call_args.args
        return {n: change["role"] for n, change in changes.items()}

    def test_ios(self):
        self.assertEqual(self.roles(1, 2), {1: 1, 2: 0x40})
        self.assertEqual(self.roles(4, 5), {4: 0, 5: 0})
        self.assertEqual(self.roles(1, 5), {1: 1, 5: 0})

    def test_no_system_role_in_container(self):
        # iPod touch 6：12.5.8 刷机后 s1、s2 都不带 role，15 的 fsck 找不到开机容器
        self.assertEqual(self.roles(3, 4, holder=None), {3: 1, 4: 0x40})
        self.assertEqual(self.roles(3, 4, holder=3), {3: 1, 4: 0x40})      # 重跑：上次已经写给自己
        self.assertEqual(self.roles(3, 4, holder=1), {3: 0, 4: 0})          # 原机带 role：照旧

    def test_macos(self):
        self.assertEqual(self.roles(6, 7, volume_group=True), {6: 1, 7: 0x40})


if __name__ == "__main__":
    unittest.main()
