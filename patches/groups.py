"""补丁由哪些步骤组成。

代码里每个 Patch 子类是一个步骤；这里按用途把步骤收成补丁，列表、--patches、--exclude 都认补丁名。
执行仍按步骤原来的先后：各步骤在内核里依次占用空闲区，换了顺序布局就变。没列出的步骤自成一个补丁。
补丁名和某个步骤同名时，--patches / --exclude 里指那个步骤。
"""

# 补丁: (说明, 步骤)
IOS = {
    "dt.device": ("device tree", "base platform compatible external_display boot_volumes rootful_data"),
    # 内核
    "kc.core": ("the kernel base plus the necessary small changes: select volume, free up space, grow, unencrypted Data, empty check, etc.",
                "base kernel64patcher boot_volumes strip art_wait apfs_unenc pmu_null usb_device "
                "root_auth ssv_livefs"),
    "kc.drivers": ("drivers: from the stock and 15.8.8 transplanted in bulk (charging, Power, panel, touch, audio, camera, motion coprocessor, NFC, fingerprint, etc.), flash storage",
                   "native_drivers rtbuddy_legacy touch_personality touchid"),
    "kc.emul": ("supplementary instructions: LSE, LDAPR etc. are emulated by the kernel", "lse_emul"),
    "kc.sep": ("old SEP protocol bridge", "legacy_sep sks_rpc sks_data"),
    "kc.sandbox": ("swap the sandbox to iOS version", "sandbox_builtin sandbox_protobox sandbox_platform sandbox_collection"),
    "kc.wifi": ("Wi-Fi", "wifi"),
    "kc.baseband": ("baseband", "hsic_ready"),
    "kc.jailbreak": ("jailbreak", "checkra1n palera1n paleinfo_runtime"),
    # 用户态
    "rootfs.system": ("write system, shared cache, launchd tasks, finalize",
                      "base_stream dyld_cache launchd_cache kernelcache mount_volumes finish set_roles"),
    "rootfs.keys": ("keybag", "keybag_own"),
    "rootfs.activate": ("activation", "apticket activation"),
    "rootfs.model": ("model files, A8 parts, memory cap and thermal", "model_files a8_parts jetsam thermal"),
    "rootfs.wifi": ("Wi-Fi/Bluetooth firmware", "wifi_firmware"),
    "rootfs.bluetooth": ("Bluetooth", "bluetooth"),
    "rootfs.baseband": ("baseband", "baseband_firmware baseband_product factorydata"),
    "rootfs.motion": ("motion data", "motion oscar"),
    "rootfs.camera": ("camera", "camera"),
    "rootfs.photos": ("Photos", "photos"),
    "rootfs.speaker": ("speaker", "speaker"),
    "rootfs.battery": ("battery health", "battery_health"),
    "rootfs.blur": ("low-quality blur", "blur_quality"),
    "rootfs.video": ("video codec", "media venc"),
    "rootfs.jailbreak": ("jailbreak environment", "checkra1n_bootstrap paleinfo rootless_bootstrap rootful_bootstrap show_apps tweaks tweaks_rootful"),
    # 苹果自己的 bug，不修系统也能用
    "apple.bugs": ("Apple bug: empty backup record, first free-signed App, iCloud login-page copy, storage name, web inspector service, scan on press App library",
                   "backupd_empty_snapshot installd_empty_containers cdp_strings storage_app_name web_inspector library_icon_scan"),
}
MACOS = {
    "dt.device": ("device tree", "base platform compatible boot_volumes bluetooth_uart backlight_force_control soc_identity speaker_safety memory_thresholds"),
    # 内核
    "kc.core": ("the kernel base plus the necessary small changes: system volume writable, VM volume, mount, JIT and signing queries, USB limits, CPU CPU accounting, etc.",
                "base syscalls gethostuuid_open iopolicy_darwin_bg task_role root_auth root_rw apfs_unenc amfi_xml_entitlements spawn_disable_aslr "
                "apfs_vm_role mount_policy nand_format_capacities amfi_map_jit multiple_jit jit_sharing amfi_trustcache_query "
                "usb_unrestricted precise_cpu_time anon_exec art_wait"),
    "kc.drivers": ("drivers: transplant macOS HID, Sandbox etc., IOSurface rename, display mode table, Wi-Fi",
                   "kextport iosurface adbe_digital_modes wlan"),
    "kc.emul": ("supplementary instructions: LSE, CAS, RCPC2, PAC, FP16 etc. are emulated by the kernel", "lse_emul"),
    "kc.audio": ("audio: volume control, hide the call path", "audio_controls audio_private"),
    "kc.mac_identity": ("Mac style model and icon",
                        "agx_core_count hw_model_identifier kext_collection_type nand_internal_icon"),
    "kc.more_swap": ("enlarge swap space", "swap_files"),
    # 用户态
    "rootfs.system": ("write system, instruction rewrite, Data, finalize", "base_stream userland data_volume finish set_roles"),
    "rootfs.controls": ("brightness, buttons, window buttons and Refract.app",
                        "autobrightness hardware_buttons winbuttons settings_app"),
    "rootfs.model": ("memory cap and fuel gauge", "jetsam gasgauge"),
}
TABLES = {"core": IOS, "macos": MACOS}


def table(target):
    """{补丁名: (说明, 步骤 id 列表)}；没有分组的系统为空。"""
    from core.target import fixed_feature
    return {name: (note, [f"{name.split('.')[0]}.{step}" for step in steps.split()])
            for name, (note, steps) in TABLES.get(fixed_feature(target.get("features", ())), {}).items()}
