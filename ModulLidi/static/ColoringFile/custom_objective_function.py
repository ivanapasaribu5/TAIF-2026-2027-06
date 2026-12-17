import numpy as np

def calculate_user_color_preferences(image_hsv):
    user_preferences = [[18, 77, 57], [50, 26, 100], [56, 100, 100], [248, 68, 54]]

    if image_hsv is None or not hasattr(image_hsv, "shape"):
        return 0.0
    if image_hsv.ndim != 3 or image_hsv.shape[2] != 3:
        return 0.0

    hsv_image = np.asarray(image_hsv)
    hue_img = hsv_image[:, :, 0].astype(np.int32)
    sat_img = hsv_image[:, :, 1].astype(np.int32)
    val_img = hsv_image[:, :, 2].astype(np.int32)

    hue_img = (hue_img * 2) % 360

    flat_hsv = np.stack([hue_img.ravel(), sat_img.ravel(), val_img.ravel()], axis=1)
    unique_hsv = np.unique(flat_hsv, axis=0)

    unique_list = [[int(h), int(s), int(v)] for h, s, v in unique_hsv]

    user_set = set(tuple(c) for c in user_preferences)
    image_set = set(tuple(c) for c in unique_list)

    if image_set == user_set:
        return 1.0

    def circular_hue_distance(h1, h2):
        d = abs(int(h1) - int(h2)) % 360
        return min(d, 360 - d)

    def color_distance(c1, c2):
        dh = circular_hue_distance(c1[0], c2[0]) / 180.0
        ds = abs(int(c1[1]) - int(c2[1])) / 255.0
        dv = abs(int(c1[2]) - int(c2[2])) / 255.0
        return dh * 0.55 + ds * 0.225 + dv * 0.225

    if len(unique_list) == 0:
        return 0.0

    total_score = 0.0
    count = 0
    for pref in user_preferences:
        best = 1.0
        for col in unique_list:
            d = color_distance(pref, col)
            if d < best:
                best = d
        total_score += max(0.0, 1.0 - best)
        count += 1

    fitness = total_score / float(count)

    matched = sum(1 for p in user_preferences if tuple(p) in image_set)
    fitness = 0.5 * fitness + 0.5 * (matched / float(len(user_preferences)))

    fitness = max(0.0, min(1.0, fitness))
    return float(fitness)