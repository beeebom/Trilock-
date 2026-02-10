import cv2
import numpy as np

def show_live_comparison():

    decrypted_video = "rcb.mp4"
    original_video = "rcb.mp4"
    encrypted_video = "encrypted_video.avi"


    print("Opening videos...")
    cap_original = cv2.VideoCapture(original_video)
    cap_encrypted = cv2.VideoCapture(encrypted_video)
    cap_decrypted = cv2.VideoCapture(decrypted_video)


    if not cap_original.isOpened():
        print(f"Error: Cannot open {original_video}")
        return
    if not cap_encrypted.isOpened():
        print(f"Error: Cannot open {encrypted_video}")
        return
    if not cap_decrypted.isOpened():
        print(f"Error: Cannot open {decrypted_video}")
        return


    fps = cap_original.get(cv2.CAP_PROP_FPS)
    width = int(cap_original.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap_original.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap_original.get(cv2.CAP_PROP_FRAME_COUNT))

    print(f"Video properties: {width}x{height} @ {fps} FPS")
    print(f"Total frames: {total_frames}")
    print("\n=== LIVE PRESENTATION MODE ===")
    print("Controls:")
    print("  - Press 'q' to quit")
    print("  - Press SPACE to pause/resume")
    print("  - Press 'r' to restart from beginning")
    print("================================\n")


    delay = int(1000 / fps) if fps > 0 else 30

    frame_count = 0
    paused = False


    cap_original.set(cv2.CAP_PROP_POS_FRAMES, 0)
    cap_encrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)
    cap_decrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)


    frames_orig = int(cap_original.get(cv2.CAP_PROP_FRAME_COUNT))
    frames_enc = int(cap_encrypted.get(cv2.CAP_PROP_FRAME_COUNT))
    frames_dec = int(cap_decrypted.get(cv2.CAP_PROP_FRAME_COUNT))
    min_frames = min(frames_orig, frames_enc, frames_dec)

    print(f"Frame counts - Original: {frames_orig}, Encrypted: {frames_enc}, Decrypted: {frames_dec}")
    print(f"Using minimum frame count: {min_frames}")


    cv2.namedWindow('Presentation - Original | Encrypted | Decrypted', cv2.WINDOW_NORMAL)


    combined_frame = None

    while True:
        if not paused:

            cap_original.set(cv2.CAP_PROP_POS_FRAMES, frame_count)
            cap_encrypted.set(cv2.CAP_PROP_POS_FRAMES, frame_count)
            cap_decrypted.set(cv2.CAP_PROP_POS_FRAMES, frame_count)

            ret1, frame_original = cap_original.read()
            ret2, frame_encrypted = cap_encrypted.read()
            ret3, frame_decrypted = cap_decrypted.read()


            if not ret1 or not ret2 or not ret3 or frame_count >= min_frames:
                print("\nReached end of video. Looping back to start...")
                frame_count = 0
                cap_original.set(cv2.CAP_PROP_POS_FRAMES, 0)
                cap_encrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)
                cap_decrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue


            if frame_encrypted.shape[:2] != frame_original.shape[:2]:
                frame_encrypted = cv2.resize(frame_encrypted, (width, height))
            if frame_decrypted.shape[:2] != frame_original.shape[:2]:
                frame_decrypted = cv2.resize(frame_decrypted, (width, height))


            label_color = (255, 255, 255)
            label_bg_color = (0, 0, 0)
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 1.2
            thickness = 3


            cv2.rectangle(frame_original, (0, 0), (width, 70), label_bg_color, -1)
            cv2.putText(frame_original, 'ORIGINAL', (20, 45), font, font_scale, label_color, thickness)

            cv2.rectangle(frame_encrypted, (0, 0), (width, 70), label_bg_color, -1)
            cv2.putText(frame_encrypted, 'ENCRYPTED', (20, 45), font, font_scale, (0, 0, 255), thickness)

            cv2.rectangle(frame_decrypted, (0, 0), (width, 70), label_bg_color, -1)
            cv2.putText(frame_decrypted, 'DECRYPTED', (20, 45), font, font_scale, (0, 255, 0), thickness)


            progress_text = f"Frame: {frame_count + 1}/{min_frames} [SYNCED]"
            cv2.putText(frame_original, progress_text, (20, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, label_color, 2)
            cv2.putText(frame_encrypted, progress_text, (20, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, label_color, 2)
            cv2.putText(frame_decrypted, progress_text, (20, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, label_color, 2)


            combined_frame = np.hstack((frame_original, frame_encrypted, frame_decrypted))

            frame_count += 1


        if combined_frame is not None:
            cv2.imshow('Presentation - Original | Encrypted | Decrypted', combined_frame)


        key = cv2.waitKey(delay) & 0xFF

        if key == ord('q'):
            print("\nQuitting presentation mode...")
            break
        elif key == ord(' '):
            paused = not paused
            if paused:
                print("\n[PAUSED] Press SPACE to resume")
            else:
                print("[RESUMED]")
        elif key == ord('r'):
            print("\nRestarting from beginning...")
            cap_original.set(cv2.CAP_PROP_POS_FRAMES, 0)
            cap_encrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)
            cap_decrypted.set(cv2.CAP_PROP_POS_FRAMES, 0)
            frame_count = 0
            paused = False


    cap_original.release()
    cap_encrypted.release()
    cap_decrypted.release()
    cv2.destroyAllWindows()

    print(f"\n✓ Presentation ended. Total frames shown: {frame_count}")

if __name__ == "__main__":
    show_live_comparison()

