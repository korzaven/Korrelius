"""施主内核（清单 derived 的 kernel）解包，打上通用启动补丁。"""
from core.patch import Patch


class Base(Patch):
    id = "kc.base"
    layer = "kc"
    role = "base"
    note = "the donor kernel and KPlooshFinder the boot patch"

    def apply(self, ctx, art=None):
        stock, output = ctx.wk("kc.stock.raw"), ctx.wk("kc.base.raw")
        ctx.tools.img4_extract(ctx.donor("kernel"), stock)
        ctx.tools.kplooshfinder(stock, output)
        return output
