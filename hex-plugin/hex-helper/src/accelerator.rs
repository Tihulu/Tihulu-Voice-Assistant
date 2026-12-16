// SPDX-License-Identifier: AGPL-3.0-only
//! Discover programs in trusted installation locations. Only a successful decode
//! with a selected hardware backend can promote a candidate to active GPU.
use crate::common::*;

#[derive(Clone, Debug)]
pub struct Candidate {
    pub path: PathBuf,
    pub kind: &'static str,
    pub force_cpu: bool,
}
fn installed_root() -> Option<PathBuf> {
    env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(Path::to_owned))
}
pub fn model_dirs() -> Vec<PathBuf> {
    let mut dirs = vec![
        data().join("models"),
        home().join(
            ".local/opt/tihulu-media-stable/preview-home/.local/share/tihulu-tv-center/models",
        ),
    ];
    if data().join("current/.hex-helper").is_file() {
        dirs.push(data().join("current/models"));
    }
    if let Some(bin) = installed_root() {
        dirs.push(bin.join("models"));
    }
    dirs
}
fn explicit(key: &str) -> Option<PathBuf> {
    env::var_os(key)
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
}
// The accelerated x64 packages use the GGML AVX2 kernels. Source builds
// and externally installed CLIs may have their own, different requirements.
fn bundled_vulkan_compatible(root: &Path) -> bool {
    // When the Windows loader is missing, spawning a linked Vulkan executable
    // can open a system DLL error dialog. A CPU-only install should stay quiet.
    #[cfg(windows)]
    if let Some(win) = env::var_os("SystemRoot") {
        if !PathBuf::from(win).join("System32/vulkan-1.dll").is_file()
            && !root.join("vulkan-1.dll").is_file()
        {
            return false;
        }
    }
    #[cfg(target_arch = "x86_64")]
    if root.join(".avx2-vulkan").is_file() {
        return std::is_x86_feature_detected!("avx2")
            && std::is_x86_feature_detected!("bmi2")
            && std::is_x86_feature_detected!("fma")
            && std::is_x86_feature_detected!("f16c")
            && std::is_x86_feature_detected!("sse4.2");
    }
    let _ = root;
    true
}
pub fn candidates() -> Vec<Candidate> {
    let mut out: Vec<Candidate> = vec![];
    let mut add = |p: Option<PathBuf>, kind: &'static str, force_cpu: bool| {
        let Some(p) = p.map(binary).filter(|p| executable(p)) else {
            return;
        };
        if !out.iter().any(|c| c.path == p && c.force_cpu == force_cpu) {
            out.push(Candidate {
                path: p,
                kind,
                force_cpu,
            });
        }
    };
    let runtimes: Vec<_> = crate::media::profiles()
        .into_iter()
        .map(|(h, _)| h.join(".local/share/tihulu-tv-center/whisper-runtime"))
        .collect();
    let mut bundles = vec![data().join("runtimes")];
    if let Some(bin) = installed_root() {
        bundles.push(bin.join("runtimes"));
    }
    let mut generic = vec![];
    // A native host or desktop launcher may not inherit the user's shell PATH.
    for bin in [home().join(".local/bin"), PathBuf::from("/usr/local/bin")] {
        generic.push(bin.join("whisper-cli"));
    }
    let mut cpu = vec![];
    for (name, kind) in [
        ("metal", "Metal"),
        ("cuda", "CUDA"),
        ("hip", "ROCm"),
        ("rocm", "ROCm"),
        ("sycl", "SYCL"),
        ("vulkan", "Vulkan"),
    ] {
        if name == "metal" && !cfg!(target_os = "macos") {
            continue;
        }
        let var = name.to_ascii_uppercase();
        add(explicit(&format!("HEX_HELPER_WHISPER_{var}")), kind, false);
        add(explicit(&format!("TIHULU_WHISPER_{var}_CLI")), kind, false);
        for root in &runtimes {
            for sub in [
                format!("build-{name}/bin"),
                format!("build-{name}/bin/Release"),
                format!("build-{name}/examples/cli"),
            ] {
                add(Some(root.join(sub).join("whisper-cli")), kind, false);
            }
            add(
                Some(root.join(format!("bin/whisper-cli-{name}"))),
                kind,
                false,
            );
        }
        let file = format!("whisper-cli-{name}");
        add(exe(&file), kind, false);
        add(Some(home().join(".local/bin").join(&file)), kind, false);
        add(
            Some(PathBuf::from("/usr/local/bin").join(&file)),
            kind,
            false,
        );
        for root in &bundles {
            if kind != "Vulkan" || bundled_vulkan_compatible(root) {
                add(Some(root.join(&file)), kind, false);
            }
        }
    }
    generic.extend(explicit("HEX_HELPER_WHISPER_CLI"));
    generic.extend(explicit("TIHULU_WHISPER_CLI"));
    generic.extend(exe("whisper-cli"));
    for root in &runtimes {
        let bin = root.join("build/bin/whisper-cli");
        // Media Center builds its baseline CLI with CUDA disabled. Other
        // installations (including Homebrew) may expose just one multi-device CLI.
        let cache = fs::read_to_string(root.join("build/CMakeCache.txt")).unwrap_or_default();
        let accel = ["CUDA", "VULKAN", "METAL", "HIP", "SYCL"]
            .iter()
            .any(|k| cache.contains(&format!("GGML_{k}:BOOL=ON")));
        if root.join(".tihulu-managed-whisper").is_file() && !accel {
            cpu.push(bin)
        } else {
            generic.push(bin)
        }
    }
    for root in &bundles {
        generic.push(root.join("whisper-cli"));
        // The bundled x64 Vulkan executable includes optimized AVX2 CPU kernels.
        // On compatible machines use it with -ng before the portable baseline.
        // Keep the baseline available if the Vulkan loader cannot be linked.
        #[cfg(target_arch = "x86_64")]
        if root.join(".avx2-vulkan").is_file() && bundled_vulkan_compatible(root) {
            cpu.push(root.join("whisper-cli-vulkan"));
        }
        cpu.push(root.join("whisper-cli-cpu"));
    }
    for p in &generic {
        add(Some(p.clone()), "Auto", false);
    }
    add(exe("whisper-cli-cpu"), "CPU", true);
    for p in cpu.into_iter().chain(generic) {
        add(Some(p), "CPU", true);
    }
    // Combined builds can normally also run with GPU explicitly disabled.
    let extra = out
        .iter()
        .filter(|c| !c.force_cpu && !out.iter().any(|s| s.force_cpu && s.path == c.path))
        .map(|c| Candidate {
            path: c.path.clone(),
            kind: "CPU",
            force_cpu: true,
        })
        .collect::<Vec<_>>();
    out.extend(extra);
    let mut seen = std::collections::HashSet::new();
    out.retain(|c| {
        seen.insert((
            c.path.canonicalize().unwrap_or_else(|_| c.path.clone()),
            c.force_cpu,
        ))
    });
    out
}
// A desktop launcher and a native browser host often have a shorter PATH
// than a terminal. Only amend library search paths for this child process.
#[cfg(target_os = "linux")]
pub fn configure(c: &mut Command, candidate: &Candidate) {
    if !matches!(candidate.kind, "CUDA" | "Auto") {
        return;
    }
    let mut libs: Vec<PathBuf> = vec![];
    let mut add = |p: PathBuf| {
        if p.is_absolute() && p.is_dir() && !libs.contains(&p) {
            libs.push(p);
        }
    };
    if let Some(paths) = env::var_os("LD_LIBRARY_PATH") {
        for p in env::split_paths(&paths) {
            add(p)
        }
    }
    // A Media Center CMake tree can contain shared libwhisper and GGML
    // libraries, even when running from outside the build directory.
    let binary = candidate
        .path
        .canonicalize()
        .unwrap_or_else(|_| candidate.path.clone());
    if let Some(bin) = binary.parent() {
        let bin = if bin.ends_with("Release") {
            bin.parent().unwrap_or(bin)
        } else {
            bin
        };
        if let Some(build) = bin
            .parent()
            .filter(|p| bin.ends_with("bin") && (p.ends_with("build-cuda") || p.ends_with("build")))
        {
            if build.join("CMakeCache.txt").is_file()
                || build
                    .parent()
                    .is_some_and(|p| p.join(".tihulu-managed-whisper").is_file())
            {
                for sub in [
                    "src",
                    "ggml/src",
                    "ggml/src/ggml-cuda",
                    "ggml/src/ggml-cpu",
                    "lib",
                ] {
                    add(build.join(sub));
                }
            }
        }
    }
    for key in ["CUDA_HOME", "CUDA_PATH", "CUDAToolkit_ROOT"] {
        if let Some(root) = explicit(key) {
            add(root.join("lib64"));
            add(root.join("targets/x86_64-linux/lib"))
        }
    }
    add(PathBuf::from("/usr/local/cuda/lib64"));
    add(PathBuf::from("/opt/cuda/lib64"));
    // Reuse the CUDA libraries shipped in an installed Media Center worker.
    // Model directories are data, never native library search paths.
    for (h, _) in crate::media::profiles() {
        let rt = h.join(".local/share/tihulu-tv-center/cuda-faster-whisper");
        if !rt.join(".tihulu-owned-faster-whisper-cuda").is_file() {
            continue;
        }
        for entry in fs::read_dir(rt.join("lib")).into_iter().flatten().flatten() {
            if !entry.file_name().to_string_lossy().starts_with("python") {
                continue;
            }
            let site = entry.path().join("site-packages/nvidia");
            for package in ["cuda_runtime", "cublas", "cudnn", "nvjitlink", "cuda_nvrtc"] {
                add(site.join(package).join("lib"))
            }
        }
    }
    if !libs.is_empty() {
        if let Ok(paths) = env::join_paths(libs) {
            c.env("LD_LIBRARY_PATH", paths);
        }
    }
}
#[cfg(not(target_os = "linux"))]
pub fn configure(_: &mut Command, _: &Candidate) {}

// Use fixed messages only. Raw subprocess output can contain local paths or
// text from the recording and must never reach an extension page.
pub fn failure(log: &str, code: i32) -> String {
    let lower = log.to_ascii_lowercase();
    let has = |words: &[&str]| words.iter().any(|w| lower.contains(w));
    if has(&[
        "unknown argument",
        "unrecognized argument",
        "unknown option",
        "unrecognised option",
        "invalid option",
        "unknown flag",
        "flag provided but not defined",
    ]) {
        return "unsupported CLI option".into();
    }
    if has(&[
        "cannot open shared object",
        "error while loading shared",
        "library not loaded",
        "not found",
        "could not load library",
        "dll load failed",
    ]) {
        for lib in [
            "libcublaslt",
            "libcublas",
            "libcudart",
            "libcuda",
            "libnvjitlink",
            "libcudnn",
            "libggml-cuda",
            "libggml",
            "libwhisper",
            "libvulkan",
            "libstdc++",
            "libgomp",
        ] {
            if lower.contains(lib) {
                return format!("{lib} missing");
            }
        }
    }
    let reason = if has(&[
        "out of memory",
        "out_of_device_memory",
        "failed to allocate",
        "insufficient memory",
    ]) {
        "insufficient device memory"
    } else if has(&[
        "no kernel image",
        "invalid device function",
        "unsupported gpu architecture",
        "unsupported toolchain",
        "unsupported ptx",
        "cuda_error_no_binary_for_gpu",
    ]) {
        "incompatible GPU architecture"
    } else if has(&[
        "insufficient driver",
        "driver version is insufficient",
        "driver mismatch",
        "cuda_error_system_driver_mismatch",
    ]) {
        "incompatible NVIDIA driver"
    } else if has(&[
        "no cuda-capable device",
        "no cuda device",
        "cuda_error_no_device",
    ]) {
        "no CUDA device"
    } else if has(&[
        "no gpu found",
        "no devices found",
        "no suitable device",
        "no vulkan device",
    ]) {
        "no GPU device"
    } else if has(&[
        "vk_error_incompatible_driver",
        "vulkan instance",
        "vulkan loader",
        "vulkan driver",
    ]) {
        "Vulkan driver or loader"
    } else if has(&[
        "flash_attn",
        "flash attention",
        "flash-attn",
        "flashattention",
    ]) {
        "flash attention failed"
    } else if has(&[
        "invalid model",
        "failed to load model",
        "bad magic",
        "invalid model data",
    ]) {
        "model load failed"
    } else if has(&[
        "cublas_status",
        "cuda error",
        "ggml_assert",
        "device lost",
        "vk_error_device_lost",
        "failed to compute",
        "failed to encode",
        "compute failed",
    ]) {
        "GPU compute failed"
    } else if has(&[
        "failed to initialize",
        "failed to initialise",
        "failed to create backend",
        "falling back to cpu",
    ]) {
        "backend initialization failed"
    } else if has(&["permission denied"]) {
        "permission denied"
    } else if has(&["timed out"]) {
        "timeout"
    } else if code == 0 {
        "no transcript file"
    } else if code < 0 {
        "process terminated"
    } else {
        return format!("exit {code}");
    };
    reason.into()
}

pub fn device(log: &str) -> Option<&'static str> {
    let lower = log.to_ascii_lowercase();
    if [
        "no gpu found",
        "no cuda-capable device",
        "failed to initialize",
        "failed to initialise",
        "failed to create backend",
        "device lost",
        "vk_error_device_lost",
        "cuda error:",
        "failed to allocate gpu",
        "falling back to cpu",
    ]
    .iter()
    .any(|x| lower.contains(x))
    {
        return None;
    }
    for line in lower.lines() {
        let Some((_, tail)) = line
            .split_once("whisper_backend_init_gpu: using ")
            .or_else(|| line.split_once("whisper_backend_init: using "))
            .or_else(|| line.split_once("whisper_backend_init_gpu: selected "))
        else {
            continue;
        };
        if !tail.contains(" backend") {
            continue;
        }
        let selected = tail.split_whitespace().next().unwrap_or_default();
        // A software ICD can be present alongside an actual GPU. Reject a
        // software selection, not an unrelated entry in the adapter list.
        let software = lower.lines().any(|entry| {
            let entry = entry.trim();
            if !["llvmpipe", "lavapipe", "swiftshader", "software rasterizer"]
                .iter()
                .any(|s| entry.contains(s))
            {
                return false;
            }
            if let Some((id, _)) = entry
                .split_once("ggml_vulkan: ")
                .map(|(_, x)| x.trim())
                .and_then(|v| v.split_once(" = "))
            {
                if id.parse::<usize>().is_ok() {
                    return selected == format!("vulkan{id}");
                }
            }
            selected.starts_with("vulkan") || entry.contains(selected)
        });
        if software {
            return None;
        }
        for (prefix, tag) in [
            ("metal", "Metal"),
            ("vulkan", "Vulkan"),
            ("cuda", "CUDA"),
            ("rocm", "ROCm"),
            ("hip", "ROCm"),
            ("sycl", "SYCL"),
            ("musa", "MUSA"),
        ] {
            if tail.starts_with(prefix) {
                return Some(tag);
            }
        }
        if tail.starts_with("gpu") {
            return Some("GPU");
        }
    }
    None
}
pub fn label(c: &Candidate) -> &'static str {
    if c.kind == "Auto" {
        "Whisper CLI"
    } else {
        c.kind
    }
}
pub fn description(list: &[Candidate]) -> Vec<&'static str> {
    let mut kinds = vec![];
    for c in list.iter().filter(|c| !c.force_cpu) {
        if !kinds.contains(&c.kind) {
            kinds.push(c.kind);
        }
    }
    kinds
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn selected_backend_only() {
        for (name, expected) in [
            ("CUDA0", "CUDA"),
            ("Vulkan0", "Vulkan"),
            ("Metal", "Metal"),
            ("ROCm0", "ROCm"),
            ("SYCL1", "SYCL"),
        ] {
            let log = format!("whisper_backend_init_gpu: using {name} backend\n");
            assert_eq!(device(&log), Some(expected));
            assert_eq!(
                device(&(log.clone() + "whisper_backend_init_gpu: failed to initialize device")),
                None
            );
            if expected == "Vulkan" {
                assert_eq!(device(&(log.clone() + "Vulkan0: llvmpipe")), None);
                assert_eq!(
                    device(&(log.clone() + "ggml_vulkan: 1 = llvmpipe")),
                    Some("Vulkan")
                );
                assert_eq!(device(&(log + "ggml_vulkan: 0 = llvmpipe")), None);
            }
        }
        assert!(device(
            "ggml_cuda_init: found 1 CUDA devices\nwhisper_backend_init_gpu: no GPU found"
        )
        .is_none());
        assert!(device(
            "whisper_init: use gpu = 1\nwhisper_backend_init_gpu: found GPU device 0: CUDA0"
        )
        .is_none());
    }
}

/// These names are for the desktop diagnostics. They never authorize a GPU path.
pub fn adapters() -> Vec<String> {
    let mut list = Vec::new();
    #[cfg(target_os = "linux")]
    for item in fs::read_dir("/sys/class/drm")
        .into_iter()
        .flatten()
        .flatten()
    {
        let node = item.file_name();
        let name = node.to_string_lossy();
        if !name.starts_with("card") || name.contains('-') {
            continue;
        }
        if let Ok(v) = fs::read_to_string(item.path().join("device/vendor")) {
            let brand = match v.trim() {
                "0x1002" | "0x1022" => "AMD",
                "0x8086" => "Intel",
                "0x10de" => "NVIDIA",
                "0x13b5" => "Arm",
                _ => continue,
            };
            list.push(brand.to_string());
        }
    }
    #[cfg(target_os = "macos")]
    if let Ok(raw) = output(
        Command::new("/usr/sbin/system_profiler").args(["SPDisplaysDataType", "-json"]),
        5,
    ) {
        if let Ok(v) = serde_json::from_str::<V>(&raw) {
            for d in v["SPDisplaysDataType"].rows() {
                if let Ok(name) = d.req("sppci_model").or_else(|_| d.req("_name")) {
                    list.push(plain(name, 90));
                }
            }
        }
    }
    #[cfg(windows)]
    {
        #[repr(C)]
        struct DisplayDevice {
            cb: u32,
            name: [u16; 32],
            description: [u16; 128],
            flags: u32,
            id: [u16; 128],
            key: [u16; 128],
        }
        #[link(name = "user32")]
        extern "system" {
            fn EnumDisplayDevicesW(
                name: *const u16,
                index: u32,
                device: *mut DisplayDevice,
                flags: u32,
            ) -> i32;
        }
        for index in 0..32 {
            // SAFETY: DISPLAY_DEVICEW is a C structure of integers with a size prefix.
            let mut device: DisplayDevice = unsafe { std::mem::zeroed() };
            device.cb = std::mem::size_of::<DisplayDevice>() as u32;
            if unsafe { EnumDisplayDevicesW(std::ptr::null(), index, &mut device, 0) } == 0 {
                break;
            }
            let n = device
                .description
                .iter()
                .position(|u| *u == 0)
                .unwrap_or(128);
            if n > 0 {
                list.push(String::from_utf16_lossy(&device.description[..n]));
            }
        }
    }
    list.sort();
    list.dedup();
    list
}
