# 🛡️ TriLock: The Ultimate Guide to Chaotic Video Encryption

Welcome to the complete manual for the **TriLock Video Encryption System**. 

Whether you are a complete beginner or a cryptography expert, this document explains **everything** from scratch: the big picture, the exact tools we used, the underlying mathematical reasons, and the step-by-step methodology of how the code actually flows.

---

## 🌟 1. The Big Picture (Explained Simply)

Imagine you need to transport a highly sensitive video file across the internet. 
Normally, people just lock the *entire* video in a single digital "safe" (standard encryption). But if a hacker manages to crack that safe, they get everything: people's faces, laptops displaying company secrets, ID cards, etc. Furthermore, locking a massive 4K video using the strongest possible math is sometimes so slow that video streaming freezes.

**TriLock works differently.** It is a smart, layered security system:
1. **AI Security Guards**: It deploys AI to watch the video and draw boxes around the truly sensitive stuff (faces, cell phones, documents).
2. **The Base Lock**: It quickly locks the entire video frame with a standard, fast safe (AES-256).
3. **The Chaotic Shredder**: For the sensitive boxes (faces/documents), it applies a "Chaotic Mathematical Shredder" (Tinkerbell Map). This scrambles the pixels in such a wildly unpredictable way that it is computationally impossible to reverse without the exact key.
4. **The Wax Seal**: Finally, it signs every frame with a digital fingerprint (RSA) to prove no one altered the video in transit.

---

## 🧰 2. Tools & Libraries Used (And Why We Chose Them)

Every Python library in this project was selected for a specific reason to balance extremely heavy math with real-time video speeds.

* **💻 Core Language**: `Python 3` — The perfect language bridging AI, video manipulation, and cryptography.
* **👁️ OpenCV (`cv2`)**: The "eyes" of the system. 
  * *Why we use it*: Used to actually open the video file, read it frame-by-frame, draw the cool futuristic HUD borders/text, run basic trackers, and export the final encrypted `.avi` video files.
* **🧮 NumPy (`numpy`)**: The "heavy lifter". 
  * *Why we use it*: A video frame is just a massive 3D grid of numbers (representing red, green, and blue pixels). NumPy allows us to do complex cryptography math on *millions* of pixels simultaneously instead of doing them one-by-one, which makes real-time chaotic encryption possible.
* **🧠 Ultralytics (YOLOv8) & PyTorch**: The "AI Brain".
  * *Why we use it*: YOLO stands for "You Only Look Once." It is the fastest object-detection neural network in the world. We use it to detect targets like laptops and mobile phones in milliseconds, powered by PyTorch acting as the backend engine.
* **🔐 PyCryptodome**: The "Master Locksmith".
  * *Why we use it*: It is a highly respected library written in C. We use it to perform standard Advanced Encryption Standard (AES) locking and to generate our RSA Digital Signatures safely.
* **📡 FFmpeg (`subprocess` / `os`)**: The "Video Plumber".
  * *Why we use it*: Used entirely for the Adaptive Bitrate (ABR) Ladder generation to compress videos so they don't buffer on bad WiFi.

---

## 🏗️ 3. Step-by-Step Methodology (How the System Flows)

When you type `python main.py`, the system goes through a rigorous chronological pipeline. 

### ▶️ Phase 1: Adaptive Bitrate (ABR) Preparation
* **What it is**: "Adaptive Bitrate" is the technology Netflix uses to lower your video quality when you enter a tunnel, so the video doesn't stop.
* **How we do it**: Before any encryption happens, the system triggers `FFmpeg` to chop your input video into 2-second segments and create a 360p, 540p, and 720p version. It creates a `manifest.json` playlist file, making the video ready for modern web streaming right out of the gate.

### ▶️ Phase 2: The AI Scan (Selective Identification)
As the video plays, OpenCV grabs a frame (an image) and asks the AI, *"What secrets are in here?"*
* **The Detectors**: It uses **Haar Cascades** and **Caffe DNN** to find human faces. It uses **YOLOv8** to find objects (laptops, phones).
* **The Smart Optimization**: Running deep AI on a 60 FPS video will fry your computer. To fix this, TriLock only runs the Heavy AI once every few frames. For the frames in between, it uses **CSRT Trackers** (simple mathematical motion trackers) to guess where the face moved. This saves massive amounts of GPU compute power.

### ▶️ Phase 3: The Dual-Layer Encryption (Locking the Data)
For every frame, we derive two completely fresh, random cryptographic keys (one for AES, one for Chaos). *Even if a hacker cracks Frame 1, they still have to crack Frame 2 from scratch.*

1. **The Global Base Layer (AES-256 in CTR Mode)**
   * We apply AES encryption to the entire frame. CTR (Counter Mode) is used because it acts as a stream cipher—meaning we don't have to awkwardly pad the video frame with fake data to make the math fit. It simply turns the picture into static noise very quickly.
2. **The Chaotic Core Layer (Tinkerbell Map + RNS)**
   * We extract the specific pixels belonging to the faces/laptops.
   * **What is Chaos Math?** The "Tinkerbell Map" is a chaotic 2D formula. In chaos theory (like the Butterfly Effect), if you change the starting number by 0.000000001, the resulting numbers become entirely different. 
   * **Confusion**: We use this unpredictable sequence of numbers to *sort and scramble* the pixels (like shuffling a deck of cards so the face is unrecognizable).
   * **Diffusion**: We then pass those numbers through the **Residue Number System (RNS)** using three coprime prime numbers (251, 241, 239). This generates a color-shifting key that is bitwise XOR'd against the pixels, altering the actual colors pseudo-randomly.

### ▶️ Phase 4: The Digital Seal (Integrity Checking)
We must guarantee that the video file was not intercepted and modified. 
* We take the encrypted frame and run it through **SHA-256**, shrinking it down to a tiny 64-character string of text (a fingerprint).
* We use an **RSA Private Key** to mathematically "sign" this fingerprint.
* During playback, the system uses an RSA Public Key to verify the signature. If a virus or hacker flips even a single pixel in the video file, the system knows, and the HUD will glow red with an `INTEGRITY: FAILED` warning.

---

## 📊 4. The Cryptographic Math (Metrics Explained Simply)

While processing, TriLock gathers statistics and saves them in `outputs/csv/`. Cryptographers use these specific formulas to prove a system is unhackable:

* **MSE (Mean Squared Error)** & **PSNR (Peak Signal-to-Noise Ratio)**
  * *What it means:* After we encrypt and decrypt the video, does it perfectly match the original? We want MSE to be `0` (zero loss of quality).
* **NPCR (Number of Pixels Change Rate)**
  * *What it means:* Imagine two identical videos, except one has *a single pixel changed*. If we run both through our encryption, the output should look 100% differently. NPCR proves the "Avalanche Effect" works.
* **UACI (Unified Average Changing Intensity)**
  * *What it means:* Measures if the brightness and colors of the encrypted video are completely random, ensuring a hacker can't use statistical light analysis to see a "ghost" outline of the encrypted face.

---

## 💻 5. Installation & Execution

### Prerequisites
Make sure you have [Python 3.8+](https://www.python.org/downloads/) installed. You will also need **FFmpeg** installed on your system path to generate the ABR pipelines.

### Setup Process
1. **Initialize a clear workspace (Virtual Environment)**
   ```bash
   python -m venv env
   env\Scripts\activate   # If on Windows
   ```
2. **Install the Core Libraries**
   ```bash
   pip install opencv-python numpy pycryptodome ultralytics torch
   ```
3. **Execute the System**
   Place an MP4 video file named `test.mp4` into the directory, then run:
   ```bash
   python main.py
   ```
4. **Authentication**
   The console will request your password (default is `1002`). Enter it to begin the cryptographic pipeline!

---

## 📂 6. What Gets Created (Output Map)

* **`abr_ladder_segments/`**: The web-streaming ready version of your video in multiple qualities.
* **`encrypted_video.avi`**: The fully protected video (looks like pure colorful static).
* **`decrypted_video.mp4`**: The lossless recovered original data.
* **`combined_original_encrypted.mp4`**: A great presentation video showing the original video on the left, and the locked video on the right.
* **`outputs/csv/metrics_summary.csv`**: A spreadsheet confirming exactly how fast the code ran and how mathematically secure the encryption was.
