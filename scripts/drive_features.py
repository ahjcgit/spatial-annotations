"""Find an enrolled drive directly by local keypoint correspondence on the CPU."""

import cv2
import numpy as np
from drive_vlm_common import intersect_over_union


class DriveFeatures:
    def __init__(self, references):
        self.sift = cv2.SIFT_create(nfeatures=1500)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self.gallery = []
        for alias, image in references:
            keys, desc = self.sift.detectAndCompute(
                cv2.cvtColor(image, cv2.COLOR_RGB2GRAY), None
            )
            self.gallery.append((alias, keys, desc, image.shape[:2]))

    def infer(self, raw):
        frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
        keys, desc = self.sift.detectAndCompute(frame, None)
        candidates = []
        if desc is None or len(keys) < 2:
            return candidates
        height, width = frame.shape
        for alias, refs, features, (h, w) in self.gallery:
            if features is None:
                continue
            links = [
                m
                for m, n in self.matcher.knnMatch(features, desc, k=2)
                if m.distance < 0.75 * n.distance
            ]
            # A scene point may support only one reference point.
            links = list(
                {
                    m.trainIdx: m for m in sorted(links, key=lambda m: -m.distance)
                }.values()
            )
            if len(links) < 6:
                continue
            src = np.float32([refs[m.queryIdx].pt for m in links])
            dst = np.float32([keys[m.trainIdx].pt for m in links])
            transform, mask = cv2.findHomography(src, dst, cv2.RANSAC, 3)
            if transform is None or mask.sum() < 6 or mask.mean() < 0.5:
                continue
            quad = cv2.perspectiveTransform(
                np.float32([[(0, 0), (w, 0), (w, h), (0, h)]]), transform
            )[0]
            if not np.isfinite(quad).all() or not cv2.isContourConvex(quad):
                continue
            l, t = quad.min(axis=0)
            r, b = quad.max(axis=0)
            if not (
                0 <= l < r <= width
                and 0 <= t < b <= height
                and cv2.contourArea(quad) >= 0.45 * (r - l) * (b - t)
            ):
                continue
            candidates.append(
                {
                    "alias": alias,
                    "box": [int(l), int(t), int(np.ceil(r)), int(np.ceil(b))],
                    "inliers": int(mask.sum()),
                    "fraction": float(mask.mean()),
                }
            )
        # At most one instance per enrolled body. Suppress mutually overlapping alternatives.
        chosen = []
        for item in sorted(
            candidates, key=lambda p: (p["inliers"], p["fraction"]), reverse=True
        ):
            if any(
                p["alias"] == item["alias"]
                or intersect_over_union(p["box"], item["box"]) >= 0.5
                for p in chosen
            ):
                continue
            chosen.append(item)
        return chosen
