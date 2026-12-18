
import cv2
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import time
from scipy.spatial import cKDTree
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

# Create mask of white crystal on black bkg
def crystal_mask(pts, r_arr, frame_size, dilate_rad):
    """Draw white circles for crystals on a black background.
    pts: Nx2 numpy array or None
    r_arr: Nx1 or 1D numpy array of radii
    """
    mask = np.zeros(frame_size[:2], dtype=np.uint8)
    if pts is None or len(pts) == 0:
        return mask

    pts_int = np.ascontiguousarray(pts, dtype=np.int32)
    radii_int = np.ascontiguousarray(r_arr.ravel() + dilate_rad, dtype=np.int32)

    for i in range(len(pts_int)):
        cv2.circle(mask, (int(pts_int[i, 0]), int(pts_int[i, 1])), radius=int(radii_int[i]), color=255, thickness=-1)
    return mask
    

def construct_mask(
    data,
    frame_size,
    dilate_rad
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create individual masks for red, green, and blue crystals.
    data: either a pd.DataFrame with ['crystal_id', 'x', 'y', 'r']
          or a NumPy array with columns [crystal_id, x, y, r].
    """
    if isinstance(data, pd.DataFrame):
        arr = data[['crystal_id', 'x', 'y', 'r']].to_numpy()
    elif isinstance(data, np.ndarray):
        arr = data
    else:
        arr = np.empty((0, 4))

    if len(arr) == 0:
        empty_mask = np.zeros(frame_size[:2], dtype=np.uint8)
        return (empty_mask, empty_mask, empty_mask)

    c_ids = arr[:, 0]
    r_mask = (c_ids == 0)
    g_mask = (c_ids == 1)
    b_mask = (c_ids == 2)

    mask_r = crystal_mask(arr[r_mask, 1:3], arr[r_mask, 3], frame_size, dilate_rad)
    mask_g = crystal_mask(arr[g_mask, 1:3], arr[g_mask, 3], frame_size, dilate_rad)
    mask_b = crystal_mask(arr[b_mask, 1:3], arr[b_mask, 3], frame_size, dilate_rad)
    
    rg = cv2.multiply(mask_r, mask_g)
    gb = cv2.multiply(mask_g, mask_b)
    br = cv2.multiply(mask_b, mask_r)
    
    return (rg, gb, br)


def extract_gb(mask: np.ndarray) -> list[tuple[float, float]]:
    # 1. Skip completely if mask is empty via fast C countNonZero
    if cv2.countNonZero(mask) < 3:
        return []

    # 2. Fast bounding box using cv2.findNonZero + cv2.boundingRect (avoids allocating np.where arrays)
    non_zero_pts = cv2.findNonZero(mask)
    if non_zero_pts is None or len(non_zero_pts) < 3:
        return []

    min_x, min_y, w, h = cv2.boundingRect(non_zero_pts)
    max_x, max_y = min_x + w, min_y + h

    # Add 1px padding boundary safely within image bounds
    pad_min_x, pad_max_x = max(0, min_x - 1), min(mask.shape[1], max_x + 1)
    pad_min_y, pad_max_y = max(0, min_y - 1), min(mask.shape[0], max_y + 1)

    cropped = mask[pad_min_y:pad_max_y, pad_min_x:pad_max_x]
    if cropped.dtype != np.uint8:
        cropped = cropped.astype(np.uint8)

    # 3. Fast thinning: prefer OpenCV C++ implementation (5x-10x faster), fallback to scikit-image
    if _HAS_XIMGPROC:
        raw_skeleton = cv2.ximgproc.thinning(cropped, thinningType=cv2.ximgproc.THINNING_ZHANGSUEN)
    elif skeletonize is not None:
        raw_skeleton = (skeletonize(cropped > 0).astype(np.uint8)) * 255
    else:
        return []
    
    # 4. Find contours on skeleton
    contours, _ = cv2.findContours(
        raw_skeleton, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE
    )
    if not contours:
        return []

    longest_cnt = max(contours, key=len)

    # 5. Shift coordinates back to full image space using vectorized C casting
    pts = longest_cnt.reshape(-1, 2).astype(float)
    pts[:, 0] += pad_min_x
    pts[:, 1] += pad_min_y

    return pts.tolist()

def find_grain_boundaries(
    masks: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> tuple[list[tuple], list[tuple], list[tuple]]:
    """Extracts centerlines via fast cropped skeletonization."""
    return (
        extract_gb(masks[0]),
        extract_gb(masks[1]),
        extract_gb(masks[2]),
    )

def find_triple_junction(gbs):
    """Finds the triple junction by locating the point that minimizes the 
    combined squared distance to all three distinct grain boundary centre lines.
    """
    gb_rg, gb_gb, gb_br = gbs

    arr_rg = np.array(gb_rg) if gb_rg else np.empty((0, 2))
    arr_gb = np.array(gb_gb) if gb_gb else np.empty((0, 2))
    arr_br = np.array(gb_br) if gb_br else np.empty((0, 2))

    if len(arr_rg) == 0 or len(arr_gb) == 0 or len(arr_br) == 0:
        return (0.0, 0.0)

    # Use the mean centroid of all lines as a robust initial search anchor
    all_pts = np.vstack([arr_rg, arr_gb, arr_br])
    anchor = np.mean(all_pts, axis=0)

    # Collect points from each boundary within a local radius of the anchor
    candidates = []
    for arr in [arr_rg, arr_gb, arr_br]:
        dists_sq = np.sum((arr - anchor) ** 2, axis=1)
        mask = dists_sq < 150**2
        if np.any(mask):
            candidates.append(arr[mask])
        else:
            candidates.append(arr)  # Fallback to full array if local mask is empty

    pool = np.vstack(candidates)

    # For every point in the local pool, compute its distance squared to each of the three legs using cKDTree
    tree_rg = cKDTree(arr_rg, leafsize=32, balanced_tree=False)
    tree_gb = cKDTree(arr_gb, leafsize=32, balanced_tree=False)
    tree_br = cKDTree(arr_br, leafsize=32, balanced_tree=False)

    d_rg, _ = tree_rg.query(pool)
    d_gb, _ = tree_gb.query(pool)
    d_br, _ = tree_br.query(pool)

    # The triple junction is the candidate point that minimises the sum of squared distances to all 3 paths
    scores = d_rg**2 + d_gb**2 + d_br**2
    best_idx = np.argmin(scores)

    return (float(pool[best_idx, 0]), float(pool[best_idx, 1]))
