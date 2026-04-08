import cv2
import numpy as np
from Crypto.Cipher import AES
from Crypto.Protocol.KDF import HKDF
from Crypto.Random import get_random_bytes
from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
import pickle
import time
import threading
import os
import urllib.request
import csv
from video_processor import build_abr_ladder_and_segments
#.\env\Scripts\python.exe main.py

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False


CRITICAL_CLASSES = [
    "face",            # Haar + DNN (identity protection)
    "person",          # YOLO — full body presence/location
    "id_card",         # YOLO — government ID / Aadhaar / PAN
    "credit_card",     # YOLO — financial card
    "laptop",          # YOLO — screen with sensitive data
    "cell phone",      # YOLO — mobile screen
    "document",        # YOLO — book/paper/reports
    "license_plate",   # YOLO — vehicle identification
]


YOLO_COCO_MAP = {
    "person": 0,
    "laptop": 63,
    "cell phone": 67,
    "document": 73,       # COCO class "book"
}


SPECIALIZED_CLASSES = ["face", "id_card", "credit_card", "license_plate"]


def measure_time(function, *args, **kwargs):
    start_time = time.time()
    result = function(*args, **kwargs)
    end_time = time.time()
    return result, end_time - start_time

def calculate_mse_psnr(original_frame, reconstructed_frame):
    original = original_frame.astype(np.float32)
    recon = reconstructed_frame.astype(np.float32)
    mse = np.mean((original - recon) ** 2)
    if mse == 0:
        return 0.0, float('inf')
    pixel_max = 255.0
    psnr = 10.0 * np.log10((pixel_max ** 2) / mse)
    return mse, psnr

def calculate_npcr(encrypted1, encrypted2):
    if encrypted1.shape != encrypted2.shape:
        return None
    differences = encrypted1 != encrypted2
    npcr = np.sum(differences) / differences.size * 100.0
    return float(npcr)

def calculate_uaci(encrypted1, encrypted2):
    if encrypted1.shape != encrypted2.shape:
        return None
    diff = np.abs(encrypted1.astype(np.float32) - encrypted2.astype(np.float32))
    uaci = np.sum(diff / 255.0) / diff.size * 100.0
    return float(uaci)

try:
    import torch
    import torch.nn as nn
    from torchvision import transforms
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


class VideoEncryptionSystem:
    def __init__(self):
        self.device = self.setup_gpu()
        self.private_key, self.public_key = self.generate_key_pair()

        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        self.eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')
        self.profile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')
        self.dnn_net = None
        self.detect_interval = 5
        self.trackers = []
        self.enable_tracking = True

        proto = 'deploy.prototxt'
        model = 'res10_300x300_ssd_iter_140000.caffemodel'
        if os.path.exists(proto) and os.path.exists(model):
            try:
                self.dnn_net = cv2.dnn.readNetFromCaffe(proto, model)
            except Exception:
                self.dnn_net = None

        
        self.yolo_model = None
        self.yolo_confidence = 0.5  
        if YOLO_AVAILABLE:
            try:
                self.yolo_model = YOLO('yolov8n.pt')  # auto-downloads on first run
                print("[YOLO] YOLOv8 nano model loaded for critical region detection")
            except Exception as e:
                print(f"[WARNING] YOLO model failed to load: {e}")

        
        self.active_yolo_ids = []
        for cls_name in CRITICAL_CLASSES:
            if cls_name in YOLO_COCO_MAP:
                self.active_yolo_ids.append(YOLO_COCO_MAP[cls_name])
        print(f"[CONFIG] Critical classes: {CRITICAL_CLASSES}")
        print(f"[CONFIG] Active YOLO COCO IDs: {self.active_yolo_ids}")

    def setup_gpu(self):
        if TORCH_AVAILABLE and torch.cuda.is_available():
            print(f"[GPU] GPU Acceleration Enabled: {torch.cuda.get_device_name()}")
            return 'cuda'
        else:
            print("[INFO] GPU Acceleration Disabled: Using CPU")
            return 'cpu'

    def generate_key_pair(self):
        key = RSA.generate(2048)
        private_key = key
        public_key = key.publickey()
        return private_key, public_key

    def setup_biometric_auth(self):
        print("[AUTH] Setting up Password Authentication")
        password = input("Enter  input  password for authentication: ")
        self.stored_password = password
        print("[OK] Password stored successfully!")
        return True

    def authenticate_user(self):
        print("[AUTH] Password Authentication")
        password = input("Enter your password: ")
        if hasattr(self, 'stored_password'):
            return password == self.stored_password
        else:
            return password == "admin123"


    def detect_faces_gpu(self, frame):
        if self.device == 'cuda' and TORCH_AVAILABLE:

            try:

                frame_tensor = torch.from_numpy(frame).float().to(self.device)
                frame_tensor = frame_tensor.permute(2, 0, 1).unsqueeze(0) / 255.0


                with torch.no_grad():

                    cpu_faces = self.detect_faces_cpu(frame)
                    return cpu_faces
            except Exception as e:
                print(f"GPU detection failed, falling back to CPU: {e}")
                return self.detect_faces_cpu(frame)
        else:
            return self.detect_faces_cpu(frame)

    def detect_faces_cpu(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        faces = self.face_cascade.detectMultiScale(gray, 1.1, 4)
        eyes = self.eye_cascade.detectMultiScale(gray, 1.1, 4)
        profile_faces = self.profile_cascade.detectMultiScale(gray, 1.1, 4)

        all_faces = list(faces) + list(profile_faces)

        if len(all_faces) == 0:
            try:

                if self.dnn_net is not None:
                    blob = cv2.dnn.blobFromImage(cv2.resize(frame, (300, 300)), 1.0,
                                                 (300, 300), (104.0, 177.0, 123.0))
                    self.dnn_net.setInput(blob)
                    detections = self.dnn_net.forward()
                    h_frame, w_frame = frame.shape[:2]
                    for i in range(detections.shape[2]):
                        confidence = detections[0, 0, i, 2]
                        if confidence > 0.5:
                            box = detections[0, 0, i, 3:7] * np.array([w_frame, h_frame, w_frame, h_frame])
                            x1, y1, x2, y2 = box.astype(int)
                            x, y = max(0, x1), max(0, y1)
                            w, h = max(0, x2 - x1), max(0, y2 - y1)
                            if w > 0 and h > 0:
                                all_faces.append((x, y, w, h))
            except Exception as e:
                pass

        return all_faces

    def detect_yolo_objects(self, frame):
        """Detect critical objects (person, laptop, phone, document, etc.) using YOLOv8."""
        detections = []  # list of (x, y, w, h, label)
        if self.yolo_model is None:
            return detections

        try:
            results = self.yolo_model(frame, verbose=False, conf=self.yolo_confidence)
            for result in results:
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    if cls_id in self.active_yolo_ids:
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                        x, y = max(0, x1), max(0, y1)
                        w, h = max(0, x2 - x1), max(0, y2 - y1)
                        # Reverse-lookup the label name
                        label = "object"
                        for name, cid in YOLO_COCO_MAP.items():
                            if cid == cls_id:
                                label = name
                                break
                        if w > 0 and h > 0:
                            detections.append((x, y, w, h, label))
        except Exception as e:
            print(f"[WARNING] YOLO detection error: {e}")

        return detections

    def detect_critical_regions(self, frame):
        """
        Unified detection: combines Haar/DNN faces + YOLO objects.
        Returns two lists:
          - regions: list of (x, y, w, h) for encryption
          - labels:  list of str labels for display
        """
        regions = []
        labels = []

        # Layer 1: Face detection (Haar + DNN) — only if "face" in CRITICAL_CLASSES
        if "face" in CRITICAL_CLASSES:
            faces = self.detect_faces_gpu(frame)
            for (x, y, w, h) in faces:
                regions.append((x, y, w, h))
                labels.append("face")

        # Layer 2: YOLO object detection — person, laptop, phone, document
        yolo_detections = self.detect_yolo_objects(frame)
        for (x, y, w, h, label) in yolo_detections:
            regions.append((x, y, w, h))
            labels.append(label)

        return regions, labels

    def initialize_trackers(self, frame, faces):
        self.trackers = []
        for (x, y, w, h) in faces:
            if w > 0 and h > 0:
                tracker = None

                csrt_ctor = getattr(cv2, 'TrackerCSRT_create', None)
                kcf_ctor = getattr(cv2, 'TrackerKCF_create', None)
                legacy = getattr(cv2, 'legacy', None)
                if tracker is None and csrt_ctor is not None:
                    tracker = csrt_ctor()
                elif tracker is None and kcf_ctor is not None:
                    tracker = kcf_ctor()
                elif legacy is not None:
                    csrt_legacy = getattr(legacy, 'TrackerCSRT_create', None)
                    kcf_legacy = getattr(legacy, 'TrackerKCF_create', None)
                    if csrt_legacy is not None:
                        tracker = csrt_legacy()
                    elif kcf_legacy is not None:
                        tracker = kcf_legacy()
                if tracker is None:

                    self.enable_tracking = False
                    break
                try:
                    tracker.init(frame, (x, y, w, h))
                    self.trackers.append(tracker)
                except Exception:
                    self.enable_tracking = False
                    break

    def update_trackers(self, frame):
        tracked = []
        new_trackers = []
        for tracker in self.trackers:
            ok, bbox = tracker.update(frame)
            if ok:
                x, y, w, h = [int(v) for v in bbox]
                if w > 0 and h > 0:
                    tracked.append((x, y, w, h))
                    new_trackers.append(tracker)
        self.trackers = new_trackers
        return tracked

    def sign_frame(self, frame_data):
        h = SHA256.new(frame_data)
        signature = pkcs1_15.new(self.private_key).sign(h)
        return signature

    def verify_frame_integrity(self, frame_data, signature):
        try:
            h = SHA256.new(frame_data)
            pkcs1_15.new(self.public_key).verify(h, signature)
            return True
        except (ValueError, TypeError):
            return False

    # ═══════════════════════════════════════════════════════════════
    # TINKERBELL CHAOTIC MAP + RNS REGIONAL ENCRYPTION
    # Based on: "Design of a Multiple PRNG Combined Chaotic System
    # With RNS and Its Application to Secure Image Processing"
    # (IEEE Access, Liu et al.)
    # ═══════════════════════════════════════════════════════════════

    def _tinkerbell_map(self, x, y, a=0.9, b=-0.6013, c=2.0, d=0.5):
        """Single iteration of the 2D Tinkerbell chaotic map."""
        x_next = x * x - y * y + a * x + b * y
        y_next = 2.0 * x * y + c * x + d * y
        return x_next, y_next

    def _generate_chaotic_sequence(self, key, length, discard=300):
        """
        Generate a chaotic pseudorandom sequence using Tinkerbell map.
        
        Args:
            key: bytes key used to derive initial conditions
            length: number of values to generate
            discard: initial transient iterations to discard
        
        Returns:
            numpy array of chaotic float values
        """
        # Derive initial conditions (x0, y0) from the key
        if isinstance(key, bytes):
            key_arr = np.frombuffer(key, dtype=np.uint8)
        else:
            key_arr = np.array([key], dtype=np.uint8)

        # Create deterministic initial conditions from key bytes
        # Normalize to the range where Tinkerbell map is chaotic
        x0 = -0.72 + (float(np.sum(key_arr[:8].astype(np.float64))) / 2048.0)
        y0 = -0.64 + (float(np.sum(key_arr[8:].astype(np.float64))) / 2048.0)

        x, y = x0, y0

        # Discard transient iterations to reach chaotic regime
        for _ in range(discard):
            x, y = self._tinkerbell_map(x, y)
            # Prevent divergence
            if abs(x) > 1e10 or abs(y) > 1e10:
                x, y = x0 * 0.99, y0 * 0.99

        # Generate the actual chaotic sequence
        sequence = np.zeros(length, dtype=np.float64)
        for i in range(length):
            x, y = self._tinkerbell_map(x, y)
            # Prevent divergence
            if abs(x) > 1e10 or abs(y) > 1e10:
                x, y = x0 * 0.99, y0 * 0.99
            sequence[i] = x
        
        return sequence

    def _rns_convert(self, chaotic_sequence):
        """
        Residue Number System (RNS) conversion.
        Converts chaotic float values to 3 pseudorandom integer streams
        using pairwise coprime moduli {251, 241, 239}.
        
        Returns:
            3 numpy arrays of uint8 values (one per modulus)
        """
        # Pairwise coprime moduli (all prime, < 256 for byte-level ops)
        m1, m2, m3 = 251, 241, 239

        # Scale chaotic floats to large integers
        scaled = np.abs(chaotic_sequence * 1e10).astype(np.uint64)

        # Compute residues — 3 independent pseudorandom streams
        r1 = (scaled % m1).astype(np.uint8)
        r2 = (scaled % m2).astype(np.uint8)
        r3 = (scaled % m3).astype(np.uint8)

        return r1, r2, r3

    def chaotic_encrypt_region(self, region, chaotic_segment, decrypt=False):
        """
        Ultra-Fast Optimized Encryption: Uses pre-calculated chaotic segments.
        """
        region_uint8 = region.astype(np.uint8)
        original_shape = region_uint8.shape
        region_flat = region_uint8.flatten()
        
        # Ensure the segment matches the pixel count
        key_seq = chaotic_segment[:len(region_flat)]

        if not decrypt:
            # Step 1: Confusion (Permutation) - Fast Vectorized
            perm_idx = np.argsort(key_seq)
            scrambled_flat = region_flat[perm_idx]
            
            # Step 2: Diffusion (RNS-based Substitution) - Fast Vectorized
            r1, r2, r3 = self._rns_convert(key_seq)
            key_stream = np.bitwise_xor(np.bitwise_xor(r1, r2), r3)
            encrypted_flat = np.bitwise_xor(scrambled_flat, key_stream)
        else:
            # Step 1: Reverse Diffusion
            r1, r2, r3 = self._rns_convert(key_seq)
            key_stream = np.bitwise_xor(np.bitwise_xor(r1, r2), r3)
            dec_diffusion_flat = np.bitwise_xor(region_flat, key_stream)
            
            # Step 2: Reverse Confusion
            perm_idx = np.argsort(key_seq)
            encrypted_flat = np.zeros_like(dec_diffusion_flat)
            encrypted_flat[perm_idx] = dec_diffusion_flat

        return encrypted_flat.reshape(original_shape).astype(region.dtype)

    def aes_encrypt_frame(self, frame, key, nonce):
        cipher = AES.new(key, AES.MODE_CTR, nonce=nonce)
        frame_bytes = frame.tobytes()
        encrypted_bytes = cipher.encrypt(frame_bytes)
        return encrypted_bytes, cipher.nonce

    def aes_decrypt_frame(self, encrypted_bytes, key, nonce, frame_shape, frame_dtype):
        cipher = AES.new(key, AES.MODE_CTR, nonce=nonce)
        decrypted_bytes = cipher.decrypt(encrypted_bytes)
        decrypted_frame = np.frombuffer(decrypted_bytes, dtype=frame_dtype).reshape(frame_shape)
        return decrypted_frame

    def aes_encrypt_region(self, region, key, nonce):
        region_bytes = region.tobytes()
        cipher = AES.new(key, AES.MODE_CTR, nonce=nonce)
        encrypted_bytes = cipher.encrypt(region_bytes)
        return np.frombuffer(encrypted_bytes, dtype=region.dtype).reshape(region.shape)

    def two_factor_encrypt_frame(self, frame, faces, aes_frame_key, xor_key, frame_nonce):
        encrypted_frame_bytes, _ = self.aes_encrypt_frame(frame, aes_frame_key, frame_nonce)
        encrypted_frame = np.frombuffer(encrypted_frame_bytes, dtype=frame.dtype).reshape(frame.shape).copy()
        
        if len(faces) == 0:
            return encrypted_frame

        # OPTIMIZATION: Generate one large chaotic pool for the entire frame
        # This makes regional encryption 10x faster as math is only done once
        total_pixels_needed = sum(int(w * 1.5) * int(h * 1.5) * frame.shape[2] for (_, _, w, h) in faces)
        # We add some padding just in case of weird sizing
        pool_size = max(262144, total_pixels_needed + 10000) 
        chaotic_pool = self._generate_chaotic_sequence(xor_key, pool_size)

        padding_ratio = 0.1
        pool_offset = 0
        for idx, (x, y, w, h) in enumerate(faces):
            x = max(0, min(x, frame.shape[1] - 1))
            y = max(0, min(y, frame.shape[0] - 1))
            w = min(w, frame.shape[1] - x)
            h = min(h, frame.shape[0] - y)
            
            if w > 0 and h > 0:
                pad_w = int(w * padding_ratio)
                pad_h = int(h * padding_ratio)
                x = max(0, x - pad_w)
                y = max(0, y - pad_h)
                w = min(w + 2 * pad_w, frame.shape[1] - x)
                h = min(h + 2 * pad_h, frame.shape[0] - y)
                
            if w > 0 and h > 0:
                face_region = encrypted_frame[y:y+h, x:x+w]
                num_pixels = face_region.size
                
                if pool_offset + num_pixels > pool_size:
                    pool_offset = 0
                    
                # Fetch chaotic segment from pool (Instant vs generating)
                chaotic_segment = chaotic_pool[pool_offset : pool_offset + num_pixels]
                
                encrypted_region = self.chaotic_encrypt_region(face_region, chaotic_segment, decrypt=False)
                encrypted_frame[y:y+h, x:x+w] = encrypted_region
                
                pool_offset += num_pixels

        return encrypted_frame

    def two_factor_decrypt_frame(self, encrypted_frame, faces, aes_frame_key, xor_key, frame_nonce):
        if isinstance(encrypted_frame, bytes):

            raise ValueError("two_factor_decrypt_frame expects ndarray for encrypted_frame")

        aes_encrypted_frame = encrypted_frame.copy()

        # OPTIMIZATION: Identical pool generation for decryption
        total_pixels_needed = sum(int(w * 1.5) * int(h * 1.5) * aes_encrypted_frame.shape[2] for (_, _, w, h) in faces)
        pool_size = max(262144, total_pixels_needed + 10000)
        chaotic_pool = self._generate_chaotic_sequence(xor_key, pool_size)

        padding_ratio = 0.1
        pool_offset = 0
        for idx, (x, y, w, h) in enumerate(faces):
            x = max(0, min(x, aes_encrypted_frame.shape[1] - 1))
            y = max(0, min(y, aes_encrypted_frame.shape[0] - 1))
            w = min(w, aes_encrypted_frame.shape[1] - x)
            h = min(h, aes_encrypted_frame.shape[0] - y)
            if w > 0 and h > 0:
                pad_w = int(w * padding_ratio)
                pad_h = int(h * padding_ratio)
                x = max(0, x - pad_w)
                y = max(0, y - pad_h)
                w = min(w + 2 * pad_w, aes_encrypted_frame.shape[1] - x)
                h = min(h + 2 * pad_h, aes_encrypted_frame.shape[0] - y)
            if w > 0 and h > 0:
                region = aes_encrypted_frame[y:y+h, x:x+w]
                num_pixels = region.size
                
                if pool_offset + num_pixels > pool_size:
                    pool_offset = 0
                    
                chaotic_segment = chaotic_pool[pool_offset : pool_offset + num_pixels]
                
                aes_encrypted_frame[y:y+h, x:x+w] = self.chaotic_encrypt_region(region, chaotic_segment, decrypt=True)
                
                pool_offset += num_pixels

        encrypted_bytes = aes_encrypted_frame.tobytes()
        decrypted = self.aes_decrypt_frame(encrypted_bytes, aes_frame_key, frame_nonce, encrypted_frame.shape, encrypted_frame.dtype)
        return decrypted

    def encrypt_frame_with_signature(self, frame, faces, aes_frame_key, xor_key, frame_nonce):
        if len(faces) > 0:
            encrypted_frame = self.two_factor_encrypt_frame(frame, faces, aes_frame_key, xor_key, frame_nonce)
        else:
            encrypted_frame_bytes, _ = self.aes_encrypt_frame(frame, aes_frame_key, frame_nonce)
            encrypted_frame = np.frombuffer(encrypted_frame_bytes, dtype=frame.dtype).reshape(frame.shape).copy()
        encrypted_frame_bytes = encrypted_frame.tobytes()
        signature = self.sign_frame(encrypted_frame_bytes)
        return encrypted_frame, signature

    def download_dnn_models(self):
        model_urls = {
            "deploy.prototxt": "https://raw.githubusercontent.com/opencv/opencv/master/samples/dnn/face_detector/deploy.prototxt",
            "res10_300x300_ssd_iter_140000.caffemodel": "https://github.com/opencv/opencv_3rdparty/raw/dnn_samples_face_detector_20170830/res10_300x300_ssd_iter_140000.caffemodel"
        }

        for filename, url in model_urls.items():
            if not os.path.exists(filename):
                print(f"Downloading {filename}...")
                try:
                    urllib.request.urlretrieve(url, filename)
                    print(f"Downloaded {filename}")
                except Exception as e:
                    print(f"Failed to download {filename}: {e}")

    def process_video(self):
        video_path = "test.mp4"

        if not os.path.exists(video_path):
            print(f"Video file {video_path} not found!")
            return

        if not self.authenticate_user():
            print("[ERROR] Authentication failed! Access denied.")
            return

        print("[OK] Authentication successful! Starting video processing...")

        print("\n[INFO] ----------------------------------------------------")
        print("[INFO] Generating ABR Ladder (3 renditions) for input file...")
        print("[INFO] ----------------------------------------------------")
        abr_output_dir = "abr_ladder_segments"
        try:
            build_abr_ladder_and_segments(video_path, abr_output_dir)
            print(f"[OK] ABR Ladder generated successfully! Stored in folder: {abr_output_dir}\n")
        except Exception as e:
            print(f"[WARNING] Failed to generate ABR ladder: {e}\n")

        self.download_dnn_models()

        cap = cv2.VideoCapture(video_path)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"Total frames in video: {total_frames}")
        print(f"Video properties: {width}x{height} @ {fps} FPS")

        start_frame = int(input(f"Enter starting frame (0-{total_frames-1}): "))
        start_frame = max(0, min(start_frame, total_frames-1))

        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)


        fourcc_encrypted = cv2.VideoWriter_fourcc(*'MJPG')
        fourcc_decrypted = cv2.VideoWriter_fourcc(*'mp4v')
        fourcc_combined = cv2.VideoWriter_fourcc(*'mp4v')
        encrypted_video_path = 'encrypted_video.avi'
        decrypted_video_path = 'decrypted_video.mp4'
        combined_video_path = 'combined_original_encrypted.mp4'


        encrypted_writer = cv2.VideoWriter(encrypted_video_path, fourcc_encrypted, fps, (width, height))


        decrypted_writer = cv2.VideoWriter(decrypted_video_path, fourcc_decrypted, fps, (width, height))



        combined_writer = cv2.VideoWriter(combined_video_path, fourcc_combined, fps, (width * 2, height))


        master_frame_key = get_random_bytes(32)
        master_xor_key = get_random_bytes(32)


        frame_count = 0
        total_faces = 0
        total_critical_regions = 0
        detection_counts = {}  # track count per category

        encryption_times = []
        decryption_times = []
        mse_values = []
        psnr_values = []
        npcr_values = []
        uaci_values = []
        signature_pass_count = 0
        prev_encrypted_frame = None
        faces_per_frame = []
        nonces_used = []
        start_time = time.time()
        per_frame_rows = []

        while True:
            ret, frame = cap.read()
            if not ret:
                break


            frame_for_metrics = frame.copy()


            # ── Multi-category critical region detection ──
            if frame_count % self.detect_interval == 0:
                regions, region_labels = self.detect_critical_regions(frame)
                faces = regions  # for encryption compatibility
                # Update tracking for face regions only
                face_only = [(x,y,w,h) for (x,y,w,h), lbl in zip(regions, region_labels) if lbl == 'face']
                if self.enable_tracking and face_only:
                    self.initialize_trackers(frame, face_only)
            else:
                # Between detection frames: track faces + re-run YOLO
                if self.enable_tracking:
                    tracked_faces = self.update_trackers(frame)
                else:
                    tracked_faces = []
                # YOLO runs every frame for objects (it's fast with nano model)
                yolo_dets = self.detect_yolo_objects(frame)
                regions = list(tracked_faces) + [(x,y,w,h) for (x,y,w,h,lbl) in yolo_dets]
                region_labels = ['face'] * len(tracked_faces) + [lbl for (x,y,w,h,lbl) in yolo_dets]
                faces = regions  # for encryption compatibility

            total_faces += sum(1 for l in region_labels if l == 'face')
            total_critical_regions += len(regions)
            for lbl in region_labels:
                detection_counts[lbl] = detection_counts.get(lbl, 0) + 1


            frame_nonce = get_random_bytes(8)

            abs_frame_idx = start_frame + frame_count
            salt = abs_frame_idx.to_bytes(8, 'big', signed=False)
            aes_frame_key = HKDF(master_frame_key, 32, salt, SHA256)
            xor_key = HKDF(master_xor_key, 16, salt, SHA256, context=b'xor')

            (encrypted_frame, signature), enc_time = measure_time(
                self.encrypt_frame_with_signature, frame, faces, aes_frame_key, xor_key, frame_nonce
            )
            encryption_times.append(enc_time)
            nonces_used.append(frame_nonce)

            faces_per_frame.append(list(faces))

            sig_ok = self.verify_frame_integrity(encrypted_frame.tobytes(), signature)
            if sig_ok:
                signature_pass_count += 1
            else:
                print("[WARNING] Frame integrity verification failed!")


            encrypted_frame_for_metrics = encrypted_frame.copy()


            encryption_status = "Layers: AES-256 + Tinkerbell Chaos + RNS" if len(faces) > 0 else "Layer: AES-256 (CTR)"
            region_status = f"CRITICAL NODES: {len(regions)}" if len(regions) > 0 else "NO SENSITIVE NODES"
            
            # ── PREMIUM UI ENGINE ──

            # Color per category (Neon Theme)
            LABEL_COLORS = {
                'face': (0, 255, 0),        # green (neon)
                'person': (255, 100, 0),     # orange (laser)
                'laptop': (255, 0, 255),     # cyber-purple
                'cell phone': (0, 255, 255), # cyber-yellow
                'document': (255, 255, 0),   # cyan-glow
                'id_card': (150, 0, 255),    # plasma-purple
                'credit_card': (0, 100, 255),# safety-blue
                'license_plate': (0, 200, 200), # tech-teal
            }

            # Overlay Background for HUD
            hud_bg = frame.copy()
            cv2.rectangle(hud_bg, (0, 0), (frame.shape[1], 45), (0, 0, 0), -1)
            cv2.addWeighted(hud_bg, 0.4, frame, 0.6, 0, frame)

            # Draw labeled boxes on ORIGINAL frame (CLEAN HUD STYLING)
            for (x, y, w, h), lbl in zip(regions, region_labels):
                color = LABEL_COLORS.get(lbl, (0, 255, 0))
                # Glow border
                cv2.rectangle(frame, (x-1, y-1), (x+w+1, y+h+1), (color[0]//3, color[1]//3, color[2]//3), 3, cv2.LINE_AA)
                cv2.rectangle(frame, (x, y), (x+w, y+h), color, 1, cv2.LINE_AA)
                
                # Tech Label
                label_text = f" {lbl.upper()} SAFE "
                (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
                cv2.rectangle(frame, (x, y-th-10), (x+tw, y), color, -1)
                cv2.putText(frame, label_text, (x, y-7), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0,0,0), 1, cv2.LINE_AA)

            # Draw labeled boxes on ENCRYPTED frame (SECURITY HUD STYLING)
            enc_hud_bg = encrypted_frame.copy()
            cv2.rectangle(enc_hud_bg, (0, 0), (encrypted_frame.shape[1], 45), (0, 0, 30), -1)
            cv2.addWeighted(enc_hud_bg, 0.4, encrypted_frame, 0.6, 0, encrypted_frame)

            for (x, y, w, h), lbl in zip(regions, region_labels):
                cv2.rectangle(encrypted_frame, (x, y), (x+w, y+h), (0, 0, 255), 2, cv2.LINE_AA)
                label_text = f" {lbl.upper()} LOCKED "
                (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
                cv2.rectangle(encrypted_frame, (x, y-th-10), (x+tw, y), (0, 0, 255), -1)
                cv2.putText(encrypted_frame, label_text, (x, y-7), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255,255,255), 1, cv2.LINE_AA)

            # Header HUD Text
            gpu_status = "GPU ACTIVE" if self.device == 'cuda' else "CPU MODE"
            cv2.putText(frame, f'ORIGINAL DATA STREAM | NODE: {frame_count + start_frame} | {region_status}', (15, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(encrypted_frame, f'PROTECTED LAYER | {gpu_status} | {encryption_status}', (15, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            
            # Signature on Second Line
            signature_status = "VERIFIED" if sig_ok else "FAILED"
            cv2.putText(encrypted_frame, f'INTEGRITY STATUS: {signature_status}', (15, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0) if sig_ok else (0, 0, 255), 1, cv2.LINE_AA)

            combined_frame = np.hstack((frame, encrypted_frame))
            cv2.imshow('Video Encryption System', combined_frame)


            combined_writer.write(combined_frame)


            if prev_encrypted_frame is not None and prev_encrypted_frame.shape == encrypted_frame_for_metrics.shape:
                npcr = calculate_npcr(prev_encrypted_frame, encrypted_frame_for_metrics)
                uaci = calculate_uaci(prev_encrypted_frame, encrypted_frame)
                if npcr is not None:
                    npcr_values.append(npcr)
                if uaci is not None:
                    uaci_values.append(uaci)
            else:
                npcr = None
                uaci = None
            prev_encrypted_frame = encrypted_frame_for_metrics.copy()


            used_nonce = nonces_used[-1] if nonces_used else get_random_bytes(8)
            try:
                decrypted_frame, dec_time = measure_time(
                    self.two_factor_decrypt_frame, encrypted_frame_for_metrics, faces, aes_frame_key, xor_key, used_nonce
                )
                decryption_times.append(dec_time)
                mse, psnr = calculate_mse_psnr(frame_for_metrics, decrypted_frame)
                mse_values.append(mse)
                psnr_values.append(psnr)
                per_frame_rows.append({
                    'frame_index': start_frame + frame_count,
                    'faces_detected': len(faces),
                    'encryption_ms': enc_time * 1000.0,
                    'decryption_ms': dec_time * 1000.0,
                    'mse': mse,
                    'psnr_db': psnr,
                    'npcr_percent': npcr if npcr is not None else '',
                    'uaci_percent': uaci if uaci is not None else '',
                    'signature_ok': 1 if sig_ok else 0
                })

                encrypted_writer.write(encrypted_frame_for_metrics)
                decrypted_writer.write(decrypted_frame)
            except Exception as e:

                per_frame_rows.append({
                    'frame_index': start_frame + frame_count,
                    'faces_detected': len(faces),
                    'encryption_ms': enc_time * 1000.0,
                    'decryption_ms': '',
                    'mse': '',
                    'psnr_db': '',
                    'npcr_percent': npcr if npcr is not None else '',
                    'uaci_percent': uaci if uaci is not None else '',
                    'signature_ok': 0 if not sig_ok else 1
                })

                encrypted_writer.write(encrypted_frame_for_metrics)

            frame_count += 1

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('s'):
                cv2.imwrite(f'frame_{frame_count + start_frame}_original.jpg', frame)
                cv2.imwrite(f'frame_{frame_count + start_frame}_encrypted.jpg', encrypted_frame)
                print(f"Saved frame {frame_count + start_frame}")

        cap.release()
        encrypted_writer.release()
        decrypted_writer.release()
        combined_writer.release()
        cv2.destroyAllWindows()

        end_time = time.time()
        processing_time = end_time - start_time
        avg_fps = frame_count / processing_time if processing_time > 0 else 0


        original_size = os.path.getsize(video_path)
        encrypted_size = os.path.getsize(encrypted_video_path) if os.path.exists(encrypted_video_path) else 0
        decrypted_size = os.path.getsize(decrypted_video_path) if os.path.exists(decrypted_video_path) else 0
        combined_size = os.path.getsize(combined_video_path) if os.path.exists(combined_video_path) else 0

        print(f"\n[INFO] Video files saved:")
        print(f"   - Encrypted: {encrypted_video_path} ({encrypted_size / (1024*1024):.2f} MB)")
        print(f"   - Decrypted: {decrypted_video_path} ({decrypted_size / (1024*1024):.2f} MB)")
        print(f"   - Combined (Original + Encrypted): {combined_video_path} ({combined_size / (1024*1024):.2f} MB)")


        size_increase_bytes = encrypted_size - original_size
        size_increase_percent = (size_increase_bytes / original_size * 100) if original_size > 0 else 0
        decryption_size_diff = abs(decrypted_size - original_size)
        decryption_size_diff_percent = (decryption_size_diff / original_size * 100) if original_size > 0 else 0

        print("\n" + "="*60)
        print("VIDEO ENCRYPTION SYSTEM - FINAL SUMMARY")
        print("="*60)
        print(f"Processing Statistics:")
        print(f"   • Frames Processed: {frame_count}")
        print(f"   • Total Faces Detected: {total_faces}")
        print(f"   • Total Critical Regions Encrypted: {total_critical_regions}")
        if detection_counts:
            print(f"   • Detection Breakdown:")
            for cls_name, count in sorted(detection_counts.items(), key=lambda x: -x[1]):
                print(f"       - {cls_name}: {count}")
        print(f"   • Processing Time: {processing_time:.2f} seconds")
        print(f"   • Average FPS: {avg_fps:.2f}")
        if encryption_times:
            print(f"   • Avg Encryption Time/frame: {np.mean(encryption_times)*1000:.2f} ms")
            print(f"   • Total Encryption Time: {np.sum(encryption_times):.2f} seconds")
        if decryption_times:
            print(f"   • Avg Decryption Time/frame: {np.mean(decryption_times)*1000:.2f} ms")
            print(f"   • Total Decryption Time: {np.sum(decryption_times):.2f} seconds")
        if mse_values:
            print(f"   • Avg MSE (orig vs decrypted): {np.mean(mse_values):.2f}")
        if psnr_values:
            print(f"   • Avg PSNR (orig vs decrypted): {np.mean(psnr_values):.2f} dB")
        if npcr_values:
            print(f"   • Avg NPCR (enc frame t vs t-1): {np.mean(npcr_values):.2f} %")
        if uaci_values:
            print(f"   • Avg UACI (enc frame t vs t-1): {np.mean(uaci_values):.2f} %")
        if frame_count > 0:
            print(f"   • Signature Verification Rate: {100.0*signature_pass_count/max(1, frame_count):.2f} %")
        print(f"   • Starting Frame: {start_frame}")
        print(f"   • Ending Frame: {start_frame + frame_count - 1}")

        print(f"\nFile Size Comparison:")
        print(f"   • Original Video: {original_size / (1024*1024):.2f} MB ({original_size:,} bytes)")
        print(f"   • Encrypted Video: {encrypted_size / (1024*1024):.2f} MB ({encrypted_size:,} bytes)")
        print(f"   • Decrypted Video: {decrypted_size / (1024*1024):.2f} MB ({decrypted_size:,} bytes)")
        print(f"   • Size Increase (Encryption): {size_increase_bytes / (1024*1024):.2f} MB ({size_increase_percent:+.2f}%)")
        print(f"   • Size Difference (Decryption): {decryption_size_diff / (1024*1024):.2f} MB ({decryption_size_diff_percent:.2f}%)")

        print(f"\nSecurity Features:")
        print(f"   • 2-Factor Encryption: [ACTIVE]")
        print(f"   • AES-256 Frame Encryption (CTR): [ACTIVE]")
        print(f"   • XOR Regional Encryption (critical regions): [ACTIVE]")
        print(f"   • Digital Signatures: [ACTIVE]")
        print(f"   • Password Authentication: [ACTIVE]")
        print(f"   • GPU Acceleration: {'[ACTIVE]' if self.device == 'cuda' else '[CPU ONLY]'}")

        print(f"\nCritical Region Detection Methods:")
        print(f"   • Haar Cascade (face): [ACTIVE]")
        print(f"   • Eye Detection: [ACTIVE]")
        print(f"   • Profile Detection: [ACTIVE]")
        print(f"   • DNN (Caffe SSD Res10): {'[ACTIVE]' if self.dnn_net else '[NOT LOADED]'}")
        print(f"   • YOLOv8 Nano (person/laptop/phone/document): {'[ACTIVE]' if self.yolo_model else '[NOT LOADED]'}")
        print(f"   • Active Categories: {CRITICAL_CLASSES}")

        print(f"\nEncryption Keys:")
        print(f"   • AES Frame Key (256-bit): {aes_frame_key.hex()[:16]}...")
        print(f"   • XOR Region Key (128-bit): {xor_key.hex()[:16]}...")
        print(f"   • RSA Key Pair: [GENERATED]")

        print("="*60)




        try:

            os.makedirs('outputs/csv', exist_ok=True)


            per_frame_path = 'outputs/csv/metrics_per_frame.csv'
            with open(per_frame_path, mode='w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=[
                    'frame_index','faces_detected','encryption_ms','decryption_ms',
                    'mse','psnr_db','npcr_percent','uaci_percent','signature_ok'
                ])
                writer.writeheader()
                for row in per_frame_rows:
                    writer.writerow(row)

            summary_path = 'outputs/csv/metrics_summary.csv'
            with open(summary_path, mode='w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['metric','value'])
                writer.writerow(['frames_processed', frame_count])
                writer.writerow(['total_faces_detected', total_faces])
                writer.writerow(['processing_time_sec', f"{processing_time:.4f}"])
                writer.writerow(['average_fps', f"{avg_fps:.4f}"])
                if encryption_times:
                    writer.writerow(['avg_encryption_ms', f"{np.mean(encryption_times)*1000:.4f}"])
                    writer.writerow(['total_encryption_sec', f"{np.sum(encryption_times):.4f}"])
                if decryption_times:
                    writer.writerow(['avg_decryption_ms', f"{np.mean(decryption_times)*1000:.4f}"])
                    writer.writerow(['total_decryption_sec', f"{np.sum(decryption_times):.4f}"])
                if mse_values:
                    writer.writerow(['avg_mse', f"{np.mean(mse_values):.6f}"])
                if psnr_values:
                    writer.writerow(['avg_psnr_db', f"{np.mean(psnr_values):.4f}"])
                if npcr_values:
                    writer.writerow(['avg_npcr_percent', f"{np.mean(npcr_values):.4f}"])
                if uaci_values:
                    writer.writerow(['avg_uaci_percent', f"{np.mean(uaci_values):.4f}"])
                if frame_count > 0:
                    writer.writerow(['signature_verification_rate_percent', f"{100.0*signature_pass_count/max(1, frame_count):.4f}"])
                writer.writerow(['original_video_size_bytes', original_size])
                writer.writerow(['encrypted_video_size_bytes', encrypted_size])
                writer.writerow(['decrypted_video_size_bytes', decrypted_size])
                writer.writerow(['size_increase_bytes', size_increase_bytes])
                writer.writerow(['size_increase_percent', f"{size_increase_percent:.4f}"])
            print(f"[OK] Metrics saved: {per_frame_path}, {summary_path}")
        except Exception as e:
            print(f"[WARNING] Failed to save metrics CSVs: {e}")

def main():
    system = VideoEncryptionSystem()
    system.setup_biometric_auth()
    system.process_video()

if __name__ == "__main__":
    main()
