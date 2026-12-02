import argparse
import json
import os
import sys

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers

OOD_DEFAULT_LABEL = "bukan_makanan_nusantara"
OOD_DISPLAY_LABEL = "Bukan Makanan Khas Nusantara"


class ChannelAttention(layers.Layer):
    """Squeeze-and-Excitation (SE) channel attention block."""

    def __init__(self, reduction_ratio=16, **kwargs):
        super().__init__(**kwargs)
        self.reduction_ratio = reduction_ratio

    def build(self, input_shape):
        channels = int(input_shape[-1])
        reduced = max(1, channels // self.reduction_ratio)
        self.gap = layers.GlobalAveragePooling2D()
        self.fc1 = layers.Dense(reduced, activation="relu")
        self.fc2 = layers.Dense(channels, activation="sigmoid")
        self.reshape = layers.Reshape((1, 1, channels))
        super().build(input_shape)

    def call(self, inputs):
        x = self.gap(inputs)
        x = self.fc1(x)
        x = self.fc2(x)
        x = self.reshape(x)
        return inputs * x

    def get_config(self):
        config = super().get_config()
        config.update({"reduction_ratio": self.reduction_ratio})
        return config


class FocalLoss(keras.losses.Loss):
    """Focal Loss supporting both sparse integer labels and one-hot labels."""

    def __init__(self, gamma=2.0, alpha=0.25, label_smoothing=0.05, name="focal_loss", **kwargs):
        super().__init__(name=name, **kwargs)
        self.gamma = gamma
        self.alpha = alpha
        self.label_smoothing = label_smoothing

    def call(self, y_true, y_pred):
        num_classes = tf.shape(y_pred)[-1]
        y_pred = tf.clip_by_value(tf.cast(y_pred, tf.float32), 1e-7, 1.0 - 1e-7)

        # Auto-convert sparse integer targets (B,) or (B, 1) -> one-hot (B, C)
        if y_true.shape.rank is not None and y_true.shape.rank == y_pred.shape.rank and y_true.shape[-1] == y_pred.shape[-1]:
            y_one_hot = tf.cast(y_true, tf.float32)
        else:
            indices = tf.cast(tf.reshape(y_true, [-1]), tf.int32)
            y_one_hot = tf.one_hot(indices, depth=num_classes, dtype=tf.float32)

        if self.label_smoothing and self.label_smoothing > 0:
            c_float = tf.cast(num_classes, tf.float32)
            y_one_hot = y_one_hot * (1.0 - self.label_smoothing) + (self.label_smoothing / c_float)

        cross_ent = -y_one_hot * tf.math.log(y_pred)
        p_t = tf.reduce_sum(y_one_hot * y_pred, axis=-1)
        focal_w = self.alpha * tf.pow(1.0 - p_t, self.gamma)
        return tf.reduce_mean(focal_w * tf.reduce_sum(cross_ent, axis=-1))

    def get_config(self):
        config = super().get_config()
        config.update({
            "gamma": self.gamma,
            "alpha": self.alpha,
            "label_smoothing": self.label_smoothing,
        })
        return config


def format_display_name(label: str) -> str:
    return label.replace("_", " ").title()


def preprocess_image(image_path: str, img_size):
    img = tf.io.read_file(image_path)
    img = tf.image.decode_image(img, channels=3, expand_animations=False)
    img = tf.image.resize(img, tuple(img_size))
    img = tf.cast(img, tf.float32) / 255.0
    return tf.expand_dims(img, axis=0)


def get_class_names(mapping: dict) -> list[str]:
    if "class_names" in mapping:
        return list(mapping["class_names"])
    idx2cls = mapping.get("idx2cls", {})
    return [idx2cls[str(i)] for i in range(len(idx2cls))]


def predict_food(
    model_path: str,
    mapping_path: str,
    image_path: str,
    top_k: int = 5,
    preloaded_model=None,
    preloaded_mapping: dict | None = None,
) -> dict:
    if preloaded_mapping is not None:
        mapping = preloaded_mapping
    else:
        with open(mapping_path, encoding="utf-8") as f:
            mapping = json.load(f)

    if preloaded_model is not None:
        model = preloaded_model
    else:
        model = keras.models.load_model(
            model_path,
            custom_objects={
                "ChannelAttention": ChannelAttention,
                "FocalLoss": FocalLoss,
            },
            compile=False,
        )

    img_size = mapping.get("img_size", [224, 224])
    class_names = get_class_names(mapping)
    nutrition_map = mapping.get("nutrition", {}) or {}
    display_map = mapping.get("display_names", {}) or {}
    region_map = mapping.get("regions", {}) or {}

    ood_class = mapping.get("ood_class", OOD_DEFAULT_LABEL)
    ood_display = mapping.get("ood_display_label", OOD_DISPLAY_LABEL)
    thresholds = mapping.get("ood_thresholds", {}) or {}
    ood_prob_min = float(thresholds.get("ood_prob_min", 0.25))
    min_nusantara_conf = float(thresholds.get("min_nusantara_conf", 0.28))
    max_norm_entropy = float(thresholds.get("max_norm_entropy", 0.82))
    ood_margin_ratio = float(thresholds.get("ood_margin_ratio", 0.65))

    img = preprocess_image(image_path, img_size)
    probs = model(img, training=False).numpy()[0]

    ood_idx = class_names.index(ood_class) if ood_class in class_names else None
    ood_prob = float(probs[ood_idx]) if ood_idx is not None else 0.0

    indo_indices = [i for i in range(len(class_names)) if i != ood_idx]
    sorted_indo = sorted(indo_indices, key=lambda i: float(probs[i]), reverse=True)
    best_indo_idx = sorted_indo[0]
    best_indo_label = class_names[best_indo_idx]
    best_indo_prob = float(probs[best_indo_idx])

    # Normalized Shannon entropy in [0, 1]
    p_safe = np.clip(probs, 1e-9, 1.0)
    norm_entropy = float(-np.sum(p_safe * np.log(p_safe)) / max(np.log(len(probs)), 1e-6))

    rejection_reason = None
    if ood_idx is not None and (
        int(np.argmax(probs)) == ood_idx
        or ood_prob >= ood_prob_min
        or ood_prob >= best_indo_prob * ood_margin_ratio
    ):
        rejection_reason = "explicit_foreign_food_class"
    elif best_indo_prob < min_nusantara_conf:
        rejection_reason = "low_nusantara_confidence"
    elif norm_entropy > max_norm_entropy and best_indo_prob < 0.50:
        rejection_reason = "high_uncertainty_entropy"

    is_nusantara = rejection_reason is None

    indo_candidates = []
    for idx in sorted_indo[: max(top_k, 3)]:
        lbl = class_names[idx]
        conf = float(probs[idx])
        indo_candidates.append({
            "label": lbl,
            "display_name": display_map.get(lbl, format_display_name(lbl)),
            "region": region_map.get(lbl, "Nusantara"),
            "is_nusantara": True,
            "confidence": round(conf, 4),
            "confidence_percent": round(conf * 100, 2),
            "nutrition": nutrition_map.get(lbl, {}) or {},
        })

    if not is_nusantara:
        non_nusantara_conf = float(np.clip(max(ood_prob, 1.0 - best_indo_prob), 0.0, 1.0))
        ood_entry = {
            "label": ood_display,
            "display_name": ood_display,
            "region": "Luar Negeri / Non-Nusantara",
            "is_nusantara": False,
            "confidence": round(non_nusantara_conf, 4),
            "confidence_percent": round(non_nusantara_conf * 100, 2),
            "nutrition": {},
        }
        top_predictions = [ood_entry] + indo_candidates[: max(0, top_k - 1)]
        return {
            "predicted_class": ood_display,
            "display_name": ood_display,
            "is_nusantara": False,
            "rejection_reason": rejection_reason,
            "ood_probability": round(ood_prob, 4),
            "entropy": round(norm_entropy, 4),
            "confidence": ood_entry["confidence"],
            "confidence_percent": ood_entry["confidence_percent"],
            "message": (
                "Foto terdeteksi bukan makanan khas Nusantara (misalnya spaghetti, pizza, "
                "burger, sushi, atau hidangan luar negeri lainnya). Silakan unggah foto "
                "makanan khas Indonesia."
            ),
            "top_predictions": top_predictions,
        }

    best_entry = indo_candidates[0]
    return {
        "predicted_class": best_entry["label"],
        "display_name": best_entry["display_name"],
        "region": best_entry["region"],
        "is_nusantara": True,
        "rejection_reason": None,
        "ood_probability": round(ood_prob, 4),
        "entropy": round(norm_entropy, 4),
        "confidence": best_entry["confidence"],
        "confidence_percent": best_entry["confidence_percent"],
        "message": None,
        "top_predictions": indo_candidates[:top_k],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--mapping", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    result = predict_food(
        args.model,
        args.mapping,
        args.image,
        args.top_k,
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
