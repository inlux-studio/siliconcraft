"""Zero-dependency offline ComfyUI API -> Drag-and-Drop LiteGraph UI Canvas converter (v5.0.0)."""
from __future__ import annotations

import hashlib
from typing import Any

# Verified against ComfyUI nodes.py, comfy_extras, ComfyUI-GGUF, ComfyUI-SeedVR2_VideoUpscaler
COMFY_UI_NODE_SCHEMAS: dict[str, dict[str, Any]] = {
    "BasicGuider": {"inputs": [("model", "MODEL", False, False, None), ("conditioning", "CONDITIONING", False, False, None)], "outputs": [("GUIDER", "GUIDER")]},
    "BasicScheduler": {"inputs": [("model", "MODEL", False, False, None), ("scheduler", "COMBO", True, False, "simple"), ("steps", "INT", True, False, 20), ("denoise", "FLOAT", True, False, 1.0)], "outputs": [("SIGMAS", "SIGMAS")]},
    "CFGGuider": {"inputs": [("model", "MODEL", False, False, None), ("positive", "CONDITIONING", False, False, None), ("negative", "CONDITIONING", False, False, None), ("cfg", "FLOAT", True, False, 1.0)], "outputs": [("GUIDER", "GUIDER")]},
    "CLIPLoader": {"inputs": [("clip_name", "COMBO", True, False, ""), ("type", "COMBO", True, False, "stable_diffusion"), ("device", "COMBO", True, False, "default")], "outputs": [("CLIP", "CLIP")]},
    "CLIPLoaderGGUF": {"inputs": [("clip_name", "COMBO", True, False, ""), ("type", "COMBO", True, False, "wan")], "outputs": [("CLIP", "CLIP")]},
    "CLIPTextEncode": {"inputs": [("clip", "CLIP", False, False, None), ("text", "STRING", True, False, "")], "outputs": [("CONDITIONING", "CONDITIONING")]},
    "CheckpointLoaderSimple": {"inputs": [("ckpt_name", "COMBO", True, False, "")], "outputs": [("MODEL", "MODEL"), ("CLIP", "CLIP"), ("VAE", "VAE")]},
    "ConditioningZeroOut": {"inputs": [("conditioning", "CONDITIONING", False, False, None)], "outputs": [("CONDITIONING", "CONDITIONING")]},
    "CreateVideo": {"inputs": [("images", "IMAGE", False, False, None), ("audio", "AUDIO", False, False, None), ("fps", "FLOAT", True, False, 24.0), ("bit_depth", "COMBO", True, False, "auto"), ("color_space", "COMBO", True, False, "sRGB"), ("codec", "COMBO", True, False, "none")], "outputs": [("VIDEO", "VIDEO")]},
    "DualCLIPLoader": {"inputs": [("clip_name1", "COMBO", True, False, ""), ("clip_name2", "COMBO", True, False, ""), ("type", "COMBO", True, False, "flux"), ("device", "COMBO", True, False, "default")], "outputs": [("CLIP", "CLIP")]},
    "EmptyFlux2LatentImage": {"inputs": [("width", "INT", True, False, 1024), ("height", "INT", True, False, 1024), ("batch_size", "INT", True, False, 1)], "outputs": [("LATENT", "LATENT")]},
    "EmptyHunyuanLatentVideo": {"inputs": [("width", "INT", True, False, 832), ("height", "INT", True, False, 480), ("length", "INT", True, False, 17), ("batch_size", "INT", True, False, 1)], "outputs": [("LATENT", "LATENT")]},
    "EmptyLTXVLatentVideo": {"inputs": [("width", "INT", True, False, 768), ("height", "INT", True, False, 512), ("length", "INT", True, False, 25), ("batch_size", "INT", True, False, 1)], "outputs": [("LATENT", "LATENT")]},
    "EmptySD3LatentImage": {"inputs": [("width", "INT", True, False, 1024), ("height", "INT", True, False, 1024), ("batch_size", "INT", True, False, 1)], "outputs": [("LATENT", "LATENT")]},
    "Flux2Scheduler": {"inputs": [("steps", "INT", True, False, 4), ("width", "INT", True, False, 1024), ("height", "INT", True, False, 1024)], "outputs": [("SIGMAS", "SIGMAS")]},
    "ImageScale": {"inputs": [("image", "IMAGE", False, False, None), ("upscale_method", "COMBO", True, False, "lanczos"), ("width", "INT", True, False, 3840), ("height", "INT", True, False, 2160), ("crop", "COMBO", True, False, "disabled")], "outputs": [("IMAGE", "IMAGE")]},
    "KSampler": {"inputs": [("model", "MODEL", False, False, None), ("positive", "CONDITIONING", False, False, None), ("negative", "CONDITIONING", False, False, None), ("latent_image", "LATENT", False, False, None), ("seed", "INT", True, True, 0), ("steps", "INT", True, False, 20), ("cfg", "FLOAT", True, False, 1.0), ("sampler_name", "COMBO", True, False, "euler"), ("scheduler", "COMBO", True, False, "simple"), ("denoise", "FLOAT", True, False, 1.0)], "outputs": [("LATENT", "LATENT")]},
    "KSamplerAdvanced": {"inputs": [("model", "MODEL", False, False, None), ("positive", "CONDITIONING", False, False, None), ("negative", "CONDITIONING", False, False, None), ("latent_image", "LATENT", False, False, None), ("add_noise", "COMBO", True, False, "enable"), ("noise_seed", "INT", True, True, 0), ("steps", "INT", True, False, 20), ("cfg", "FLOAT", True, False, 1.0), ("sampler_name", "COMBO", True, False, "euler"), ("scheduler", "COMBO", True, False, "simple"), ("start_at_step", "INT", True, False, 0), ("end_at_step", "INT", True, False, 10000), ("return_with_leftover_noise", "COMBO", True, False, "disable")], "outputs": [("LATENT", "LATENT")]},
    "KSamplerSelect": {"inputs": [("sampler_name", "COMBO", True, False, "euler")], "outputs": [("SAMPLER", "SAMPLER")]},
    "LTXVConditioning": {"inputs": [("positive", "CONDITIONING", False, False, None), ("negative", "CONDITIONING", False, False, None), ("frame_rate", "FLOAT", True, False, 24.0)], "outputs": [("positive", "CONDITIONING"), ("negative", "CONDITIONING")]},
    "LoadImage": {"inputs": [("image", "COMBO", True, False, "example.png")], "outputs": [("IMAGE", "IMAGE"), ("MASK", "MASK")]},
    "LoraLoaderModelOnly": {"inputs": [("model", "MODEL", False, False, None), ("lora_name", "COMBO", True, False, ""), ("strength_model", "FLOAT", True, False, 1.0)], "outputs": [("MODEL", "MODEL")]},
    "MiniMaxH3ImageToVideo": {"inputs": [("clip", "CLIP", False, False, None), ("vae", "VAE", False, False, None), ("first_frame", "IMAGE", False, False, None), ("last_frame", "IMAGE", False, False, None), ("prompt", "STRING", True, False, ""), ("width", "INT", True, False, 864), ("height", "INT", True, False, 480), ("length", "INT", True, False, 124)], "outputs": [("positive", "CONDITIONING"), ("LATENT", "LATENT")]},
    "RandomNoise": {"inputs": [("noise_seed", "INT", True, True, 0)], "outputs": [("NOISE", "NOISE")]},
    "SamplerCustomAdvanced": {"inputs": [("noise", "NOISE", False, False, None), ("guider", "GUIDER", False, False, None), ("sampler", "SAMPLER", False, False, None), ("sigmas", "SIGMAS", False, False, None), ("latent_image", "LATENT", False, False, None)], "outputs": [("output", "LATENT"), ("denoised_output", "LATENT")]},
    "SaveImage": {"inputs": [("images", "IMAGE", False, False, None), ("filename_prefix", "STRING", True, False, "SiliconCraft")], "outputs": []},
    "SaveVideo": {"inputs": [("video", "VIDEO", False, False, None), ("filename_prefix", "STRING", True, False, "SiliconCraft"), ("format", "COMBO", True, False, "mp4"), ("codec", "COMBO", True, False, "h264")], "outputs": []},
    "SeedVR2LoadDiTModel": {"inputs": [("torch_compile_args", "TORCH_COMPILE_ARGS", False, False, None), ("model", "COMBO", True, False, ""), ("device", "COMBO", True, False, "mps:0"), ("blocks_to_swap", "INT", True, False, 0), ("swap_io_components", "BOOLEAN", True, False, False), ("offload_device", "COMBO", True, False, "cpu"), ("cache_model", "BOOLEAN", True, False, False), ("attention_mode", "COMBO", True, False, "sdpa")], "outputs": [("SEEDVR2_DIT", "SEEDVR2_DIT")]},
    "SeedVR2LoadVAEModel": {"inputs": [("torch_compile_args", "TORCH_COMPILE_ARGS", False, False, None), ("model", "COMBO", True, False, ""), ("device", "COMBO", True, False, "mps:0"), ("encode_tiled", "BOOLEAN", True, False, False), ("encode_tile_size", "INT", True, False, 1024), ("encode_tile_overlap", "INT", True, False, 128), ("decode_tiled", "BOOLEAN", True, False, True), ("decode_tile_size", "INT", True, False, 1024), ("decode_tile_overlap", "INT", True, False, 128), ("tile_debug", "COMBO", True, False, "false"), ("offload_device", "COMBO", True, False, "cpu"), ("cache_model", "BOOLEAN", True, False, False)], "outputs": [("SEEDVR2_VAE", "SEEDVR2_VAE")]},
    "SeedVR2VideoUpscaler": {"inputs": [("image", "IMAGE", False, False, None), ("dit", "SEEDVR2_DIT", False, False, None), ("vae", "SEEDVR2_VAE", False, False, None), ("seed", "INT", True, True, 42), ("resolution", "INT", True, False, 1080), ("max_resolution", "INT", True, False, 2160), ("batch_size", "INT", True, False, 5), ("uniform_batch_size", "BOOLEAN", True, False, False), ("temporal_overlap", "INT", True, False, 0), ("prepend_frames", "INT", True, False, 0), ("color_correction", "COMBO", True, False, "wavelet"), ("input_noise_scale", "FLOAT", True, False, 0.0), ("latent_noise_scale", "FLOAT", True, False, 0.0), ("offload_device", "COMBO", True, False, "cpu"), ("enable_debug", "BOOLEAN", True, False, False)], "outputs": [("IMAGE", "IMAGE")]},
    "UNETLoader": {"inputs": [("unet_name", "COMBO", True, False, ""), ("weight_dtype", "COMBO", True, False, "default")], "outputs": [("MODEL", "MODEL")]},
    "UnetLoaderGGUF": {"inputs": [("unet_name", "COMBO", True, False, "")], "outputs": [("MODEL", "MODEL")]},
    "VAEDecode": {"inputs": [("samples", "LATENT", False, False, None), ("vae", "VAE", False, False, None)], "outputs": [("IMAGE", "IMAGE")]},
    "VAEDecodeAudio": {"inputs": [("samples", "LATENT", False, False, None), ("vae", "VAE", False, False, None)], "outputs": [("AUDIO", "AUDIO")]},
    "VAEDecodeTiled": {"inputs": [("samples", "LATENT", False, False, None), ("vae", "VAE", False, False, None), ("tile_size", "INT", True, False, 512), ("overlap", "INT", True, False, 64), ("temporal_size", "INT", True, False, 64), ("temporal_overlap", "INT", True, False, 8)], "outputs": [("IMAGE", "IMAGE")]},
    "VAELoader": {"inputs": [("vae_name", "COMBO", True, False, "")], "outputs": [("VAE", "VAE")]},
    "WanImageToVideo": {"inputs": [("positive", "CONDITIONING", False, False, None), ("negative", "CONDITIONING", False, False, None), ("vae", "VAE", False, False, None), ("clip_vision_output", "CLIP_VISION_OUTPUT", False, False, None), ("start_image", "IMAGE", False, False, None), ("ref_pad_image", "IMAGE", False, False, None), ("width", "INT", True, False, 832), ("height", "INT", True, False, 480), ("length", "INT", True, False, 17), ("batch_size", "INT", True, False, 1)], "outputs": [("positive", "CONDITIONING"), ("negative", "CONDITIONING"), ("latent", "LATENT")]},
}


def convert_comfy_api_to_ui_canvas(
    api_workflow: dict[str, Any],
    *,
    title: str = "INLUX SiliconCraft Zero-CUDA Workflow",
    note_text: str = "",
) -> dict[str, Any]:
    if not isinstance(api_workflow, dict) or not api_workflow:
        raise ValueError("api_workflow must be a non-empty ComfyUI API node dictionary.")

    raw_keys = sorted(
        (k for k, v in api_workflow.items() if isinstance(v, dict) and v.get("class_type")),
        key=lambda s: (0, int(s)) if str(s).isdigit() else (1, str(s)),
    )
    if not raw_keys:
        raise ValueError("api_workflow contains no valid ComfyUI node objects with class_type.")
    id_map: dict[str, int] = {str(k): idx + 1 for idx, k in enumerate(raw_keys)}
    deps: dict[str, set[str]] = {str(k): set() for k in raw_keys}
    for k in raw_keys:
        node = api_workflow[k]
        if not isinstance(node, dict):
            continue
        for val in (node.get("inputs") or {}).values():
            if isinstance(val, list) and len(val) == 2 and str(val[0]) in id_map:
                deps[str(k)].add(str(val[0]))

    layers: dict[str, int] = {}
    def _layer(nid: str, visiting: set[str]) -> int:
        if nid in layers:
            return layers[nid]
        if nid in visiting:
            return 0
        visiting.add(nid)
        d = deps.get(nid) or set()
        lv = 0 if not d else max(_layer(src, visiting) + 1 for src in d)
        visiting.remove(nid)
        layers[nid] = lv
        return lv

    for k in raw_keys:
        _layer(str(k), set())

    col_buckets: dict[int, list[str]] = {}
    for k in raw_keys:
        col_buckets.setdefault(layers[str(k)], []).append(str(k))

    def _out_type(src_cls: str, slot_idx: int) -> str:
        spec = COMFY_UI_NODE_SCHEMAS.get(src_cls)
        if spec and 0 <= slot_idx < len(spec["outputs"]):
            return spec["outputs"][slot_idx][1]
        return "*"

    node_input_slots: dict[int, list[dict[str, Any]]] = {}
    node_widgets: dict[int, list[Any]] = {}
    node_outputs: dict[int, list[dict[str, Any]]] = {}

    for k in raw_keys:
        node = api_workflow[k]
        nid = id_map[str(k)]
        cls = str(node.get("class_type") or "UnknownNode")
        raw_in = node.get("inputs") or {}
        spec = COMFY_UI_NODE_SCHEMAS.get(cls)

        in_slots: list[dict[str, Any]] = []
        widgets: list[Any] = []
        if spec:
            used: set[str] = set()
            for iname, itype, is_widget, has_cag, default_val in spec["inputs"]:
                used.add(iname)
                val = raw_in.get(iname, default_val)
                if isinstance(val, list) and len(val) == 2 and str(val[0]) in id_map:
                    in_slots.append({"name": iname, "type": itype, "link": None})
                    if is_widget:
                        in_slots[-1]["widget"] = {"name": iname}
                elif not is_widget:
                    in_slots.append({"name": iname, "type": itype, "link": None})
                else:
                    widgets.append(val)
                    if has_cag:
                        widgets.append("fixed")
            for extra_k, extra_v in raw_in.items():
                if extra_k not in used and isinstance(extra_v, list) and len(extra_v) == 2 and str(extra_v[0]) in id_map:
                    in_slots.append({"name": extra_k, "type": "*", "link": None})
            outs = [{"name": oname, "type": otype, "links": [], "slot_index": idx} for idx, (oname, otype) in enumerate(spec["outputs"])]
        else:
            for extra_k, extra_v in raw_in.items():
                if isinstance(extra_v, list) and len(extra_v) == 2 and str(extra_v[0]) in id_map:
                    in_slots.append({"name": extra_k, "type": "*", "link": None})
                else:
                    widgets.append(extra_v)
            outs = [{"name": "OUTPUT", "type": "*", "links": [], "slot_index": 0}]

        node_input_slots[nid] = in_slots
        node_widgets[nid] = widgets
        node_outputs[nid] = outs

    links: list[list[Any]] = []
    next_link_id = 1
    for k in raw_keys:
        node = api_workflow[k]
        tgt_id = id_map[str(k)]
        raw_in = node.get("inputs") or {}
        slot_by_name = {s["name"]: idx for idx, s in enumerate(node_input_slots[tgt_id])}
        for iname, val in raw_in.items():
            if isinstance(val, list) and len(val) == 2 and str(val[0]) in id_map:
                src_key = str(val[0])
                src_id = id_map[src_key]
                src_slot = int(val[1])
                src_cls = str((api_workflow[src_key] or {}).get("class_type") or "")
                ltype = _out_type(src_cls, src_slot)
                tgt_slot = slot_by_name.get(iname, 0)
                lid = next_link_id
                next_link_id += 1
                links.append([lid, src_id, src_slot, tgt_id, tgt_slot, ltype])
                node_input_slots[tgt_id][tgt_slot]["link"] = lid
                if node_input_slots[tgt_id][tgt_slot]["type"] == "*":
                    node_input_slots[tgt_id][tgt_slot]["type"] = ltype
                while len(node_outputs[src_id]) <= src_slot:
                    idx_new = len(node_outputs[src_id])
                    node_outputs[src_id].append({"name": ltype, "type": ltype, "links": [], "slot_index": idx_new})
                node_outputs[src_id][src_slot]["links"].append(lid)

    ui_nodes: list[dict[str, Any]] = []
    note_id = len(raw_keys) + 1
    if note_text:
        ui_nodes.append({
            "id": note_id, "type": "Note", "title": title,
            "pos": [40, -180], "size": [780, 150], "flags": {}, "order": 0, "mode": 0,
            "inputs": [], "outputs": [], "properties": {"text": note_text},
            "widgets_values": [note_text], "color": "#232", "bgcolor": "#353",
        })

    order_counter = 1 if note_text else 0
    for col in sorted(col_buckets.keys()):
        for row_idx, k in enumerate(col_buckets[col]):
            node = api_workflow[k]
            nid = id_map[k]
            cls = str(node.get("class_type") or "UnknownNode")
            meta_title = str(((node.get("_meta") or {}).get("title")) or cls)
            w_vals = node_widgets[nid]
            h_est = max(110, 62 + 28 * max(len(node_input_slots[nid]), len(node_outputs[nid])) + 28 * len(w_vals))
            if cls == "CLIPTextEncode":
                h_est = max(h_est, 190)
            ui_nodes.append({
                "id": nid, "type": cls, "title": meta_title,
                "pos": [60 + col * 430, 40 + row_idx * 340], "size": [360, min(460, h_est)],
                "flags": {}, "order": order_counter, "mode": 0,
                "inputs": node_input_slots[nid], "outputs": node_outputs[nid],
                "properties": {"Node name for S&R": cls}, "widgets_values": w_vals,
            })
            order_counter += 1

    return {
        "id": hashlib.sha256(f"{title}:{len(ui_nodes)}:{len(links)}".encode("utf-8")).hexdigest()[:32],
        "revision": 0,
        "last_node_id": note_id if note_text else len(raw_keys),
        "last_link_id": next_link_id - 1,
        "nodes": ui_nodes,
        "links": links,
        "groups": [],
        "config": {},
        "extra": {
            "ds": {"scale": 0.72, "offset": [80, 220]},
            "frontendVersion": "1.18.0",
            "inlux_siliconcraft": {"version": "4.1.0", "format": "comfyui_ui_canvas_drag_drop"},
        },
        "version": 0.4,
    }
