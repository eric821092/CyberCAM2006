"""Run Kendryte's 106-point face_landmark.kmodel on CyberCAM Linux."""

import cv2
import numpy as np
from walnutpi_kpu import get_nncase


class FaceLandmark106:
    INPUT_SIZE = 192  # Kendryte face_landmark model from kmodel_v2.10.0.tgz

    def __init__(self, model_path):
        # CyberCAM's FACE_DETECT already imports nncase 2.11 in this process.
        # Importing 2.10 too raises pybind11: TensorDesc is already registered.
        # The official v2.10 landmark model was load-tested with runtime 2.11.
        nn = get_nncase("2.11")
        self.nn = nn
        self.kpu = nn.Interpreter()
        self.kpu.load_model(str(model_path))
        self.kpu.set_input_tensor(0, nn.RuntimeTensor.from_numpy(
            np.zeros((1, 3, self.INPUT_SIZE, self.INPUT_SIZE), dtype=np.uint8)))

    def run(self, bgr, box):
        size = self.INPUT_SIZE
        scale = size / (max(box.w, box.h) * 1.5)
        cx = (box.x + box.w / 2) * scale
        cy = (box.y + box.h / 2) * scale
        matrix = np.array([[scale, 0, size / 2 - cx],
                           [0, scale, size / 2 - cy]], dtype=np.float32)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        warped = cv2.warpAffine(rgb, matrix, (size, size),
                                flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        chw = np.ascontiguousarray(warped.transpose(2, 0, 1)[None, ...])
        self.kpu.set_input_tensor(0, self.nn.RuntimeTensor.from_numpy(chw))
        self.kpu.run()
        pred = self.kpu.get_output_tensor(0).to_numpy().reshape(-1).astype(np.float32).copy()
        if pred.size != 212:
            raise RuntimeError("Unexpected face_landmark output: {} values".format(pred.size))
        # Exact mapping used by Kendryte face_dense_landmark.cc post_process.
        pred += (pred + 1) * (size / 2)
        inverse = cv2.invertAffineTransform(matrix)
        return cv2.transform(pred.reshape(1, 106, 2), inverse)[0]
