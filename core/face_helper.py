from pathlib import Path


def detect_facecam_crop(video_path: Path) -> str:
    """Detect face position in a video and return an FFmpeg crop filter for a 1080x640 facecam box."""
    default_crop = "crop=iw*0.34:ih*0.44:iw*0.66:ih*0.54"
    try:
        import cv2
    except ImportError:
        return default_crop

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return default_crop

    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        if w <= 0 or h <= 0:
            return default_crop

        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        cascade_alt = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
        )
        if cascade.empty() and cascade_alt.empty():
            return default_crop

        sample_indices = (
            [int(total_frames * r) for r in (0.15, 0.35, 0.5, 0.65, 0.85)]
            if total_frames > 5
            else [0]
        )
        boxes: list[tuple[int, int, int, int]] = []
        for idx in sample_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.equalizeHist(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
            faces = cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=3, minSize=(24, 24)
            ) if not cascade.empty() else ()
            if len(faces) == 0 and not cascade_alt.empty():
                faces = cascade_alt.detectMultiScale(
                    gray, scaleFactor=1.1, minNeighbors=3, minSize=(24, 24)
                )
            if len(faces) > 0:
                # Pick the largest face in the frame
                fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                boxes.append((int(fx), int(fy), int(fw), int(fh)))

        if not boxes:
            return default_crop

        boxes.sort(key=lambda b: b[0])
        mid = len(boxes) // 2
        fx, fy, fw, fh = boxes[mid]
        cx = fx + fw / 2.0
        cy = fy + fh / 2.0

        # Target aspect ratio 1080:640 = 1.6875
        crop_h = max(int(fh * 2.6), int(h * 0.32))
        crop_h = min(crop_h, h)
        crop_w = int(crop_h * (1080.0 / 640.0))
        if crop_w > w:
            crop_w = w
            crop_h = int(crop_w * (640.0 / 1080.0))

        x = int(max(0, min(w - crop_w, cx - crop_w / 2.0)))
        y = int(max(0, min(h - crop_h, cy - crop_h / 2.0)))
        return f"crop={crop_w}:{crop_h}:{x}:{y}"
    except Exception:
        return default_crop
    finally:
        cap.release()
