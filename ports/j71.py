"""Systems the iPad Air Wi-Fi (J71) can install. Keys are the system names under systems/. Same kernel as the cellular J72, same drivers, just no baseband."""
from ports.donors import donor, parts
from ports.s5l8960x import ports

PORTS = {
    **ports(baseband=False, tested=("ios13", "ios14", "ios15", "ios16")),       # 13-15 have on-device user reports (#164); 16 same as J72
    # macOS 12 on A7: J96 (iPad mini 4) iPadOS 15.8.8 kernel + A7 12.5.8 transplanted drivers + macOS 12.6 userland
    # (single volume, leaves the SEP keybag untouched). Same recipe as the mini 2 (J85); experimental, not yet validated on this exact model.
    "macos12": {
        "experimental": True,
        "default_placement": "new",
        "userland": "mac",
        "kernel_family": "ios15",
        # enable the swap compressor + a larger swap file; no per-process memory cap, like macOS
        "bootargs": "amfi_get_out_of_my_way=1 cs_enforcement_disable=1 max_task_pmem=0 "
                    "IOUSBDeviceController-configuration=standardBringup kernelmanagerd=1 "
                    "ipc_control_port_options=0 vm_compressor=4",
        "volumes": {
            "mode": "independent",
            "names": {"system": "SystemMac12", "data": "DataMac12"},
            "min_slice": 3,
            "single_volume": True,
            "volume_group": False,
        },
        "data_protection": "none",
        "data_protection_modes": ["none", "encrypted"],
        "source_profiles": {
            "j96": donor("j96", "19H422"), "j97": donor("j97", "19H422"),
            "j96_13": parts("j96", "17H35", "kernel"),
            "mac": {"build": "21G115", "rootfs_entry": "078-70950-018.dmg", "ipsw": "UniversalMac_12.6_21G115_Restore.ipsw"},
        },
        "derived": {"kernel": "j96-19H422/KernelCache", "fstab_dt": "j97-19H422/DeviceTree.jsonc",
                    "mac_kernel": "j274-21G115/kernel.raw"},
        "xnu_sites": "patches.device.s5l8960x.macos12.kc.xnu_sites",
        "kc_sites": "patches.system.macos12.kc.kc_sites",
        # kernel-patch addresses are written against the iPad Air 2 kernel and remapped to J96 here; the A7 GPU and display drivers are in moved
        "kernel_reference": "j81-19H422/kernel.raw",
        "kernel_moved": "patches.device.s5l8960x.macos12.kc.moved",
        "macos_extras": ["patches.device.s5l8960x.macos12.rootfs.ipados", "patches.device.s5l8960x.macos12.rootfs.gasgauge",
                         # enlarge the window-button touch targets (toggle window_button_targets, on by default)
                         "patches.system.macos12.rootfs.winbuttons"],
        "dsc_patches": [
            "patches.system.macos12.rootfs.metal_compiler",
            "patches.system.macos12.rootfs.native_rotation",
            "patches.system.macos12.rootfs.nanozone",
            "patches.system.macos12.rootfs.jsc_jit",
            "patches.system.macos12.rootfs.lse_tramp",
            "patches.device.s5l8960x.macos12.rootfs.malloc_pages",     # A7: libmalloc returns memory in 16 KB user pages
        ],
        "patches": ["rootfs.set_roles", "ibss.pmu_hib_flag"],      # the latter: a hibernate flag left after an interrupted sleep is not carried into the next boot
        "refract_boot_logo": False,
        # steps used on iPad Air 2 / iPad mini 4 that this model has not tried yet; remove one once tested
        "exclude": ["ibec.tz0_native", "ibec.video_rotation", "dt.speaker_safety",
                    "kc.abort_recover", "kc.agx_core_count", "kc.amfi_xml_entitlements", "kc.audio_controls", "kc.nand_format_capacities",
                    "kc.nand_internal_icon", "kc.nullfs", "kc.precise_cpu_time", "kc.spawn_disable_aslr", "kc.timer_wake_dark", "kc.trackpad_personality",
                    "kc.vm_all_cpus", "kc.volfs",
                    "rootfs.autobrightness", "rootfs.hardware_buttons", "rootfs.ios_activation", "rootfs.oscar", "rootfs.settings_app",
                    "rootfs.speaker_dsp", "rootfs.trim"],
        "features": ["macos"],
    },
}
