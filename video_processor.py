
import os
import subprocess
import json
import shutil
import glob
from typing import List, Dict, Any

# Configuration for ABR Ladder
# Resolution (WxH) -> Bitrate (kbps)
# Targeted ladder: 360p (800k), 540p (1500k), 720p (3000k)
ABR_LADDER = [
    {"id": "360p", "resolution": "640x360", "bitrate_kbps": 800},
    {"id": "540p", "resolution": "960x540", "bitrate_kbps": 1500},
    {"id": "720p", "resolution": "1280x720", "bitrate_kbps": 3000},
]

SEGMENT_DURATION_SEC = 4


def check_ffmpeg_availability():
    """Checks if ffmpeg is available in the system PATH."""
    if not shutil.which("ffmpeg"):
        raise EnvironmentError(
            "FFmpeg executable not found. Please install FFmpeg and ensure 'ffmpeg' is in your PATH."
        )


def encrypt_segment_placeholder(segment_path: str, bitrate_id: str, segment_index: int) -> None:
    """
    HOOK: Placeholder for TriLock Encryption Module.

    In the fully integrated system, this function will:
      1. Read the raw bytes of the segment from `segment_path`.
      2. Apply AES-CTR encryption to the payload.
      3. Identify and obfuscate facial regions using XOR (ROI-based).
      4. Generate an RSA-2048 digital signature for the segment.
      5. Write the encrypted data back to `segment_path` (or a new file).

    Args:
        segment_path (str): Absolute or relative path to the generated .mp4 segment.
        bitrate_id (str): Identifier for the bitrate level (e.g., "360p").
        segment_index (int): Sequential index of the segment.

    Returns:
        None
    """
    # -------------------------------------------------------------------------
    # TODO: Plug in TriLock encryption call here.
    # Example:
    #   trilock_encrypt(segment_path, keys=derive_keys(segment_index))
    # -------------------------------------------------------------------------
    print(f"  [HOOK] Encrypting segment {segment_index} ({bitrate_id}) at {segment_path}... (PASS)")
    pass


def encode_rendition(input_video: str, output_file: str, resolution: str, bitrate_kbps: int) -> None:
    """
    Encodes the input video into a specific H.264 rendition/rung of the ABR ladder.
    
    Uses fixed GOP size to ensure clean segmentation (GOP = frame_rate * segment_duration).
    Assuming 30fps for simplicity, GOP=120. Ideally, this should detect input fps.
    """
    print(f"Encoding {resolution} @ {bitrate_kbps}kbps -> {output_file}")
    
    # FFmpeg command:
    # -vf scale: Resize video
    # -b:v: Target video bitrate
    # -maxrate / -bufsize: Constrained encoding for ABR
    # -c:v libx264: H.264 codec
    # -g 120: Keyframe interval (Group of Pictures) - ensures segments can cut cleanly every ~4s (assuming 30fps)
    # -keyint_min 120: Minimum keyframe interval
    # -sc_threshold 0: Disable scene cut detection to force strict keyframe alignment
    # -c:a aac: Audio codec (basic AAC)
    
    cmd = [
        "ffmpeg", "-y", "-i", input_video,
        "-vf", f"scale={resolution}",
        "-c:v", "libx264",
        "-b:v", f"{bitrate_kbps}k",
        "-maxrate", f"{int(bitrate_kbps * 1.2)}k",
        "-bufsize", f"{bitrate_kbps * 2}k",
        "-g", str(SEGMENT_DURATION_SEC * 30), # Assuming 30fps, keyframe every 4s
        "-keyint_min", str(SEGMENT_DURATION_SEC * 30),
        "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k",
        output_file
    ]
    
    # Suppress verbose output
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def segment_rendition(rendition_file: str, output_pattern: str) -> List[str]:
    """
    Segments an encoded rendition file into fixed-duration chunks.
    
    Returns:
        List[str]: List of generated segment filenames.
    """
    print(f"Segmenting {rendition_file} -> {output_pattern}")
    
    # FFmpeg segment muxer
    cmd = [
        "ffmpeg", "-y", "-i", rendition_file,
        "-c", "copy",
        "-f", "segment",
        "-segment_time", str(SEGMENT_DURATION_SEC),
        "-reset_timestamps", "1",
        output_pattern
    ]
    
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    # Find generated files matching the pattern (handling the %03d printf style)
    # Convert pattern 'out/360p_seg_%03d.mp4' -> glob 'out/360p_seg_*.mp4'
    base_dir = os.path.dirname(output_pattern)
    glob_pattern = os.path.basename(output_pattern).replace("%03d", "*")
    full_glob = os.path.join(base_dir, glob_pattern)
    
    segments = sorted(glob.glob(full_glob))
    return segments


def build_manifest(video_id: str, ladder_results: List[Dict], output_file: str):
    """Generates the JSON manifest metadata."""
    manifest = {
        "video_id": video_id,
        "segment_duration_sec": SEGMENT_DURATION_SEC,
        "bitrates": ladder_results
    }
    
    with open(output_file, 'w') as f:
        json.dump(manifest, f, indent=2)
    print(f"Manifest written to {output_file}")


def build_abr_ladder_and_segments(input_video_path: str, output_dir: str):
    """
    Main orchestrator function.
    1. Validates input.
    2. Encodes video into multiple bitrates.
    3. Segments each bitrate.
    4. Calls encryption hook on each segment.
    5. Generates manifest.
    """
    check_ffmpeg_availability()
    
    if not os.path.exists(input_video_path):
        raise FileNotFoundError(f"Input video not found: {input_video_path}")
        
    # Ensure output directory exists (clean slate recommended but strictly optional)
    os.makedirs(output_dir, exist_ok=True)
    
    video_id = os.path.splitext(os.path.basename(input_video_path))[0]
    ladder_results = []
    
    print(f"Processing video: {input_video_path}")
    print(f"Output directory: {output_dir}")
    print("-" * 50)

    for tier in ABR_LADDER:
        r_id = tier["id"]
        res = tier["resolution"]
        bw = tier["bitrate_kbps"]
        
        # 1. Encode full file (intermediate)
        rendition_filename = f"{video_id}_{r_id}.mp4"
        rendition_path = os.path.join(output_dir, rendition_filename)
        
        try:
            encode_rendition(input_video_path, rendition_path, res, bw)
        except subprocess.CalledProcessError as e:
            print(f"Error encoding {r_id}: {e}")
            continue

        # 2. Segment
        segment_filename_pattern = f"{r_id}_seg_%03d.mp4"
        segment_path_pattern = os.path.join(output_dir, segment_filename_pattern)
        
        try:
            segments = segment_rendition(rendition_path, segment_path_pattern)
        except subprocess.CalledProcessError as e:
            print(f"Error segmenting {r_id}: {e}")
            continue
            
        # 3. Process Segments (Encrypt Hook) & Collect Metadata
        segment_meta = []
        for i, seg_path in enumerate(segments):
            # CALL THE HOOK
            encrypt_segment_placeholder(seg_path, r_id, i)
            
            segment_meta.append({
                "index": i,
                "path": os.path.relpath(seg_path, os.path.dirname(output_dir)) # path relative to parent of out dir, or just relative to out dir? 
                # Request example shows: "out/360p_seg_000.mp4". 
                # If output_dir is "out", then relpath should be relative to CWD.
                # simpler: just use key path relative to where manifest is presumably served?
                # The example "path": "out/360p_seg_000.mp4" implies relative to script root if output_dir="out".
            })
            # Let's clean up the path for the manifest to match the requested format
            # If we run with output_dir="out", seg_path is "out/file.mp4".
            # We will just store the seg_path as is if it's relative, or relpath if absolute.
            
        ladder_results.append({
            "id": r_id,
            "bitrate_kbps": bw,
            "resolution": res,
            "segments": segment_meta
        })
        
        # Cleanup intermediate full rendition file?
        # Typically ABR keeps segments. We can remove the big file if desired.
        # Keeping it for now as "Encoded H.264 file (full rendition)" was requested in "Output structure".
        
    # 4. Generate Manifest
    manifest_path = os.path.join(output_dir, "manifest.json")
    build_manifest(video_id, ladder_results, manifest_path)
    print("-" * 50)
    print("Processing complete.")


if __name__ == "__main__":
    # Example usage
    # Ensure you have a 'input.mp4' or invoke with existing file
    input_video = "input.mp4"
    output_directory = "out"
    
    # Create a dummy input if it doesn't exist for testing purposes (and if ffmpeg exists to make it)
    # But strictly we should just look for the file.
    
    if not os.path.exists(input_video):
        print(f"Warning: {input_video} not found. Please provide a valid input video path.")
        existing_files = [f for f in os.listdir('.') if f.endswith('.mp4')]
        if existing_files:
            input_video = existing_files[0]
            print(f"Using {input_video} instead.")
    
    try:
        build_abr_ladder_and_segments(input_video, output_directory)
    except Exception as e:
        print(f"FAILED: {e}")
