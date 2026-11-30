#!/usr/bin/env python3
"""
LG_DefaceTrack — deface 增强版：在 deface 基础上加"漏检帧补框"，其余能力原样保留。

原理：只替换 deface.video_detect 一处——在检测到人脸后、打码前，
插一层 IoU 跟踪。检测到脸就更新框，漏检帧沿用上一帧的框，
连续漏检超过 --max-miss 帧才丢弃（防止镜头切换后乱打）。

deface 自带的所有参数都能用：--keep-audio 保留音轨、--replacewith 遮罩模式、
--boxes、--scale、--ffmpeg-config、批量处理、摄像头预览等。

用法：
  python deface_track.py input.mp4 --keep-audio --replacewith mosaic --thresh 0.15
  python deface_track.py *.mp4 --keep-audio --replacewith solid --max-miss 20
"""
import argparse
import sys

import numpy as np

import deface.deface as df
from deface.centerface import CenterFace


def iou(a, b):
    """两个框的 IoU，a/b 为 [x1,y1,x2,y2]"""
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
    area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
    return inter / (area_a + area_b - inter + 1e-6)


class FaceTracker:
    """检测 + 帧间复用：漏检帧沿用上一帧的框"""

    def __init__(self, max_miss=15, iou_thresh=0.2):
        self.max_miss = max_miss
        self.iou_thresh = iou_thresh
        self.tracks = []   # [{'box': [x1,y1,x2,y2], 'score': float, 'miss': int}]

    def update(self, dets):
        """dets 是 deface 输出的 [x1,y1,x2,y2,score] 数组，返回补框后的 dets"""
        used = set()

        for t in self.tracks:
            best_i, best_score = -1, 0.0
            for i, d in enumerate(dets):
                if i in used:
                    continue
                s = iou(t["box"], d[:4])
                if s > best_score:
                    best_score, best_i = s, i
            if best_i >= 0 and best_score >= self.iou_thresh:
                d = dets[best_i]
                t["box"] = list(d[:4])
                t["score"] = float(d[4])
                t["miss"] = 0
                used.add(best_i)
            else:
                t["miss"] += 1

        for i, d in enumerate(dets):
            if i not in used:
                self.tracks.append({
                    "box": list(d[:4]),
                    "score": float(d[4]),
                    "miss": 0,
                })

        self.tracks = [t for t in self.tracks if t["miss"] <= self.max_miss]

        # 拼回 deface 期望的 [x1,y1,x2,y2,score] 格式
        if not self.tracks:
            return np.empty(shape=[0, 5], dtype=np.float32)
        out = np.array([t["box"] + [t["score"]] for t in self.tracks], dtype=np.float32)
        return out


def patched_video_detect(*args, **kwargs):
    """替换 df.video_detect：在检测后插跟踪。tracker 由参数传入。"""
    tracker = kwargs.pop("tracker")
    original_detect = kwargs.pop("_original_detect")

    # 临时把 anonymize_frame 包一层，在它收到 dets 前先过跟踪器
    original_anonymize = df.anonymize_frame
    state = {"frame_count": 0, "detected": 0, "reused": 0}

    def tracking_anonymize(dets, frame, *a, **kw):
        state["frame_count"] += 1
        n_det = len(dets)
        fused = tracker.update(dets)
        if n_det > 0:
            state["detected"] += 1
        elif len(fused) > 0:
            state["reused"] += 1
        return original_anonymize(fused, frame, *a, **kw)

    df.anonymize_frame = tracking_anonymize
    try:
        return original_detect(*args, **kwargs)
    finally:
        df.anonymize_frame = original_anonymize
        print(f"[跟踪补框] 总帧 {state['frame_count']}，检测到 {state['detected']}，"
              f"复用补框 {state['reused']}")


def build_parser():
    """复制 deface 的参数解析器，额外加 --max-miss"""
    parser = argparse.ArgumentParser(
        description='Video anonymization by face detection (with tracking)', add_help=False)
    parser.add_argument('input', nargs='*')
    parser.add_argument('--output', '-o', default=None, metavar='O')
    parser.add_argument('--thresh', '-t', default=0.2, type=float, metavar='T')
    parser.add_argument('--scale', '-s', default=None, metavar='WxH')
    parser.add_argument('--preview', '-p', default=False, action='store_true')
    parser.add_argument('--boxes', default=False, action='store_true')
    parser.add_argument('--draw-scores', default=False, action='store_true')
    parser.add_argument('--mask-scale', default=1.3, type=float, metavar='M')
    parser.add_argument('--replacewith', default='blur',
                        choices=['blur', 'solid', 'none', 'img', 'mosaic'])
    parser.add_argument('--replaceimg', default='replace_img.png')
    parser.add_argument('--mosaicsize', default=20, type=int, metavar='width')
    parser.add_argument('--keep-audio', '-k', default=False, action='store_true')
    parser.add_argument('--ffmpeg-config', default={"codec": "libx264"}, type=__import__('json').loads)
    parser.add_argument('--backend', default='auto', choices=['auto', 'onnxrt', 'opencv'])
    parser.add_argument('--execution-provider', '--ep', default=None, metavar='EP')
    parser.add_argument('--keep-metadata', '-m', default=False, action='store_true')
    parser.add_argument('--max-miss', default=15, type=int, metavar='N',
                        help='连续漏检多少帧后停止复用（默认 15）')
    parser.add_argument('--version', action='version', version=df.__version__ + '-track')
    parser.add_argument('--help', '-h', action='help')
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.input:
        parser.print_help()
        print('\nPlease supply at least one input path.')
        sys.exit(1)

    if args.input == ['cam']:
        args.input = ['<video0>']
        args.preview = True

    # 用猴子补丁替换 deface 的 video_detect，其余逻辑全部走 deface 原版
    # 每个视频各用一个新 tracker，批量处理时互不串扰
    original_detect = df.video_detect
    df.video_detect = lambda *a, **kw: patched_video_detect(
        *a,
        tracker=FaceTracker(max_miss=args.max_miss),
        _original_detect=original_detect,
        **kw)

    # 复用 deface 的 main()，它内部会调用 df.video_detect
    # 需要把 args 塞回 deface 的 parse_cli_args
    df.parse_cli_args = lambda: args
    df.main()


if __name__ == '__main__':
    main()
