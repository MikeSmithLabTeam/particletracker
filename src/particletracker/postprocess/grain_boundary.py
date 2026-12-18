
import cv2
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import time
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
try:
    from skimage.morphology import skeletonize
except ImportError:
    skeletonize = None

# Check once if OpenCV's fast C++ thinning is available
_HAS_XIMGPROC = hasattr(cv2, "ximgproc") and hasattr(cv2.ximgproc, "thinning")

def time_it(func):
    def wrapper(*args, **kwargs):
        print(f"running {func.__name__}")
        start = time.perf_counter()
        result = func(*args, **kwargs)
        end = time.perf_counter()
        print(f"[{func.__name__}] took {end - start:.4f} seconds")
        return result
    return wrapper

def mask_polygon(frame_size, pt_list, dilation_rad):
    mask = 255*np.ones(frame_size[:2], dtype=np.uint8)

    if pt_list is not None:
        poly = np.array([[p[0], p[1]] for p in pt_list], dtype=np.int32)
        cv2.fillPoly(mask, [poly],  0)
        
        # Shrink the white polygon region
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilation_rad, dilation_rad))
        mask = cv2.dilate(mask, kernel, iterations=3)
        
    return mask

def crystal_mask(df, frame_size, dilate_rad):
    """Draw filled white circles at dataframe x/y coordinates on a black mask."""
    mask = np.zeros(frame_size[:2], dtype=np.uint8)
    radius = int(round(dilate_rad))

    if radius < 0:
        raise ValueError("dilate_rad must be non-negative")

    points = df[["x", "y"]].to_numpy(dtype=float)
    if not np.isfinite(points).all():
        raise ValueError("x and y coordinates must be finite")

    for x, y in np.rint(points).astype(np.int32):
        cv2.circle(mask, (int(x), int(y)), radius, 255, thickness=-1)

    return mask
    

def construct_mask(
    data,
    frame_size,
    dilate_rad
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create individual masks for red, green, and blue gbs.
    data: either a pd.DataFrame with ['crystal_id', 'x', 'y', 'r']
          or a NumPy array with columns [crystal_id, x, y, r].
    """
    gb_01 = data[data['gb01']]
    gb_02 = data[data['gb02']]
    gb_12 = data[data['gb12']]

    mask_01 = crystal_mask(gb_01, frame_size, dilate_rad)
    mask_02 = crystal_mask(gb_02, frame_size, dilate_rad)
    mask_12 = crystal_mask(gb_12, frame_size, dilate_rad)

    
    return (mask_01, mask_02, mask_12)

def centerline_from_mask(mask: np.ndarray, smooth_sigma: float = 2.0) -> np.ndarray:
    """Return the largest component's centerline as original-image (x, y) points."""
    binary = (np.asarray(mask) > 0).astype(np.uint8)
    if binary.ndim != 2:
        raise ValueError("mask must be a 2D image")
    if smooth_sigma < 0:
        raise ValueError("smooth_sigma must be non-negative")

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        return np.empty((0, 2), dtype=float)

    largest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    component = (labels == largest).astype(np.uint8)

    y, x = np.nonzero(component)
    points = np.column_stack((x, y)).astype(np.float32)
    if len(points) == 1:
        return points.astype(float)

    rect = cv2.minAreaRect(points.reshape(-1, 1, 2))
    box = cv2.boxPoints(rect)
    edges = np.roll(box, -1, axis=0) - box
    axis = edges[np.argmax(np.linalg.norm(edges, axis=1))]
    axis /= np.linalg.norm(axis)

    if axis[1] < 0 or (np.isclose(axis[1], 0) and axis[0] < 0):
        axis = -axis

    normal = np.array([axis[1], -axis[0]])
    along = points @ axis
    across = points @ normal
    padding = 2

    transform = np.array([
        [normal[0], normal[1], padding - across.min()],
        [axis[0], axis[1], padding - along.min()],
    ], dtype=np.float32)

    width = int(np.ceil(np.ptp(across))) + 2 * padding + 1
    height = int(np.ceil(np.ptp(along))) + 2 * padding + 1
    rotated = cv2.warpAffine(
        component * 255,
        transform,
        (width, height),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )

    row_y, center_x = [], []
    for y, row in enumerate(rotated):
        occupied_x = np.flatnonzero(row)
        if occupied_x.size:
            row_y.append(y)
            center_x.append((occupied_x[0] + occupied_x[-1]) / 2)

    center_x = np.asarray(center_x, dtype=float)
    if smooth_sigma and len(center_x) > 2:
        center_x = gaussian_filter1d(center_x, smooth_sigma, mode="nearest")

    aligned_points = np.column_stack((center_x, row_y))
    inverse = cv2.invertAffineTransform(transform)
    return aligned_points @ inverse[:, :2].T + inverse[:, 2]

# def extract_02(mask: np.ndarray) -> list[tuple[float, float]]:
#     # 1. Skip completely if mask is empty via fast C countNonZero
#     if cv2.countNonZero(mask) < 3:
#         return []

#     # 2. Fast bounding box using cv2.findNonZero + cv2.boundingRect (avoids allocating np.where arrays)
#     non_zero_pts = cv2.findNonZero(mask)
#     if non_zero_pts is None or len(non_zero_pts) < 3:
#         return []

#     min_x, min_y, w, h = cv2.boundingRect(non_zero_pts)
#     max_x, max_y = min_x + w, min_y + h

#     # Add 1px padding boundary safely within image bounds
#     pad_min_x, pad_max_x = max(0, min_x - 1), min(mask.shape[1], max_x + 1)
#     pad_min_y, pad_max_y = max(0, min_y - 1), min(mask.shape[0], max_y + 1)

#     cropped = mask[pad_min_y:pad_max_y, pad_min_x:pad_max_x]
#     if cropped.dtype != np.uint8:
#         cropped = cropped.astype(np.uint8)

    

#     # 3. Fast thinning: prefer OpenCV C++ implementation (5x-10x faster), fallback to scikit-image
#     if _HAS_XIMGPROC:
#         raw_skeleton = cv2.ximgproc.thinning(cropped, thinningType=cv2.ximgproc.THINNING_ZHANGSUEN)
#     elif skeletonize is not None:
#         raw_skeleton = (skeletonize(cropped > 0).astype(np.uint8)) * 255
#     else:
#         return []
    
#     # 4. Find contours on skeleton
#     contours, _ = cv2.findContours(
#         raw_skeleton, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE
#     )
#     if not contours:
#         return []

#     longest_cnt = max(contours, key=len)

#     # 5. Shift coordinates back to full image space using vectorized C casting
#     pts = longest_cnt.reshape(-1, 2).astype(float)
#     pts[:, 0] += pad_min_x
#     pts[:, 1] += pad_min_y

#     return pts.tolist()

# def find_grain_boundaries(
#     masks: tuple[np.ndarray, np.ndarray, np.ndarray],
# ) -> tuple[list[tuple], list[tuple], list[tuple]]:
#     """Extracts centerlines via fast cropped skeletonization."""
#     return (
#         extract_02(masks[0]),
#         extract_02(masks[1]),
#         extract_02(masks[2]),
#     )

def find_triple_junction(gbs):
    """Finds the triple junction by locating the point that minimizes the 
    combined squared distance to all three distinct grain boundary centre lines.
    """
    arr_01, arr_02, arr_12 = gbs

    # Use the mean centroid of all lines as a robust initial search anchor
    all_pts = np.vstack([arr_01, arr_02, arr_12])
    anchor = np.mean(all_pts, axis=0)

    # Collect points from each boundary within a local radius of the anchor
    candidates = []
    for arr in [arr_01, arr_02, arr_12]:
        dists_sq = np.sum((arr - anchor) ** 2, axis=1)
        mask = dists_sq < 150**2
        if np.any(mask):
            candidates.append(arr[mask])
        else:
            candidates.append(arr)  # Fallback to full array if local mask is empty

    pool = np.vstack(candidates)

    # For every point in the local pool, compute its distance squared to each of the three legs using cKDTree
    tree_01 = cKDTree(arr_01, leafsize=32, balanced_tree=False)
    tree_02 = cKDTree(arr_02, leafsize=32, balanced_tree=False)
    tree_12 = cKDTree(arr_12, leafsize=32, balanced_tree=False)

    d_01, _ = tree_01.query(pool)
    d_02, _ = tree_02.query(pool)
    d_12, _ = tree_12.query(pool)

    # The triple junction is the candidate point that minimises the sum of squared distances to all 3 paths
    scores = d_01**2 + d_02**2 + d_12**2
    best_idx = np.argmin(scores)

    return (float(pool[best_idx, 0]), float(pool[best_idx, 1]))
