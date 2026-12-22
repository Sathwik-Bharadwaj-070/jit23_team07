"""Train the 4-crop seed classifier (Rice, Wheat, Ragi, Chana Dal).

Layout expected under backend/datasets/seed_images/:
    Rice/  Wheat/  Ragi/  Chana Dal/        <- required, exact folder names
    Not_Seed/                                <- optional, photos that are NOT seeds

Run from backend/ (in a Python 3.10-3.12 venv with tensorflow installed):
    python image_processing/train_cnn_classifier.py
"""
import os
import json
import numpy as np
import tensorflow as tf
from tensorflow.keras import layers, models

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, '..', 'datasets', 'seed_images')
MODELS_DIR = os.path.join(BASE_DIR, '..', 'models')
IMG_SIZE = (160, 160)
BATCH_SIZE = 16
EPOCHS_HEAD = 15
EPOCHS_FINE_TUNE = 12

REQUIRED = ['Rice', 'Wheat', 'Ragi', 'Chana Dal']
OPTIONAL = ['Not_Seed']
IMG_EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
MIN_PER_CLASS = 30      # below this the script stops: the model would just memorise
WARN_PER_CLASS = 60


def check_dataset():
    if not os.path.isdir(DATA_DIR):
        raise SystemExit(f'Dataset folder not found: {DATA_DIR}')
    found = {d for d in os.listdir(DATA_DIR) if os.path.isdir(os.path.join(DATA_DIR, d))}
    missing = [c for c in REQUIRED if c not in found]
    if missing:
        raise SystemExit(f'Missing class folder(s): {missing}. Folder names must be exactly: {REQUIRED}')
    extra = sorted(found - set(REQUIRED) - set(OPTIONAL))
    if extra:
        # an unexpected folder would silently become a 5th/6th class and wreck predictions
        raise SystemExit(f'Unexpected folder(s) in seed_images: {extra}. Remove them or rename. Allowed: {REQUIRED + OPTIONAL}')
    counts = {}
    for c in REQUIRED + [o for o in OPTIONAL if o in found]:
        counts[c] = sum(f.lower().endswith(IMG_EXT) for f in os.listdir(os.path.join(DATA_DIR, c)))
    print('Photos per class:', counts)
    too_few = [c for c, n in counts.items() if c in REQUIRED and n < MIN_PER_CLASS]
    if too_few:
        raise SystemExit(f'Need at least {MIN_PER_CLASS} photos in: {too_few}. Training on fewer gives a model that only looks accurate.')
    low = [c for c, n in counts.items() if n < WARN_PER_CLASS]
    if low:
        print(f'NOTE: {low} have under {WARN_PER_CLASS} photos - accuracy will improve with more.')
    # imbalance: tell the user, class weights below compensate
    nums = [counts[c] for c in REQUIRED]
    if max(nums) > 2.5 * min(nums):
        print('NOTE: classes are imbalanced (>2.5x). Class weights are applied, but similar counts per class work best.')
    return counts


def build_datasets():
    kw = dict(validation_split=0.2, seed=42, image_size=IMG_SIZE, batch_size=BATCH_SIZE)
    train_ds = tf.keras.utils.image_dataset_from_directory(DATA_DIR, subset='training', **kw)
    val_ds = tf.keras.utils.image_dataset_from_directory(DATA_DIR, subset='validation', **kw)
    class_names = train_ds.class_names
    train_ds = train_ds.shuffle(300).prefetch(tf.data.AUTOTUNE)
    val_ds = val_ds.prefetch(tf.data.AUTOTUNE)
    return train_ds, val_ds, class_names

def class_weights(train_ds, n_classes):
    counts = np.zeros(n_classes)
    for _, y in train_ds.unbatch():
        counts[int(y)] += 1
    total = counts.sum()
    raw = np.array([total / (n_classes * max(c, 1)) for c in counts])
    mean_raw = raw.mean()
    softened = np.sqrt(raw / mean_raw) * mean_raw
    return {i: float(w) for i, w in enumerate(softened)}


def build_model(num_classes):
    aug = models.Sequential([
        layers.RandomFlip('horizontal_and_vertical'),
        layers.RandomRotation(0.3),
        layers.RandomZoom(0.2),
        layers.RandomContrast(0.2),
        layers.RandomBrightness(0.2),
    ])
    base = tf.keras.applications.MobileNetV2(input_shape=IMG_SIZE + (3,), include_top=False, weights='imagenet')
    base.trainable = False
    inputs = tf.keras.Input(shape=IMG_SIZE + (3,))
    x = aug(inputs)
    x = tf.keras.applications.mobilenet_v2.preprocess_input(x)
    x = base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)
    outputs = layers.Dense(num_classes, activation='softmax')(x)
    return tf.keras.Model(inputs, outputs), base


def report(model, val_ds, class_names):
    y_true, y_pred = [], []
    for x, y in val_ds:
        y_true += y.numpy().tolist()
        y_pred += np.argmax(model.predict(x, verbose=0), axis=1).tolist()
    n = len(class_names)
    cm = np.zeros((n, n), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    print('\nConfusion matrix (rows = true, columns = predicted):')
    print('%-12s' % '' + ''.join('%11s' % c[:10] for c in class_names))
    for i, c in enumerate(class_names):
        print('%-12s' % c[:11] + ''.join('%11d' % v for v in cm[i]))
    print('\nPer-class accuracy:')
    worst = 1.0
    for i, c in enumerate(class_names):
        tot = cm[i].sum()
        acc = cm[i][i] / tot if tot else 0.0
        worst = min(worst, acc)
        print(f'  {c:10s} {acc*100:5.1f}%  ({tot} val photos)')
    return worst


def main():
    check_dataset()
    train_ds, val_ds, class_names = build_datasets()
    print('Classes:', class_names)
    cw = class_weights(train_ds, len(class_names))
    model, base = build_model(len(class_names))

    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss='sparse_categorical_crossentropy', metrics=['accuracy'])
    early = tf.keras.callbacks.EarlyStopping(monitor='val_accuracy', patience=5, restore_best_weights=True)
    print('\n=== Stage 1: training the classification head ===')
    model.fit(train_ds, validation_data=val_ds, epochs=EPOCHS_HEAD, class_weight=cw, callbacks=[early])

    print('\n=== Stage 2: fine-tuning top MobileNetV2 layers ===')
    base.trainable = True
    for layer in base.layers[:-30]:
        layer.trainable = False
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-5), loss='sparse_categorical_crossentropy', metrics=['accuracy'])
    model.fit(train_ds, validation_data=val_ds, epochs=EPOCHS_FINE_TUNE, class_weight=cw, callbacks=[early])

    _, acc = model.evaluate(val_ds, verbose=0)
    print(f'\nOverall validation accuracy: {acc*100:.1f}%')
    worst = report(model, val_ds, class_names)
    if worst < 0.7:
        print('\nWARNING: at least one crop is below 70% - check the confusion matrix, then add more/varied photos for the confused crops.')

    os.makedirs(MODELS_DIR, exist_ok=True)
    model.save(os.path.join(MODELS_DIR, 'cnn_crop_classifier.keras'))
    with open(os.path.join(MODELS_DIR, 'cnn_class_names.json'), 'w') as f:
        json.dump(class_names, f)
    print(f'\nSaved model + class names to {os.path.abspath(MODELS_DIR)}. Restart `python app.py` from the SAME venv to use it.')


if __name__ == '__main__':
    main()
