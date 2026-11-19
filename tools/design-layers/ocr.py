"""Text in a picture, read by Apple's Vision framework on this Mac (nothing is sent
anywhere), through pyobjc. lines(path) -> [{text, confidence, box: [x, y, w, h], words:
[{text, box}]}] with boxes in pixels from the top left."""
import re

import Quartz
import Vision
from Foundation import NSURL


def lines(path, languages=None):
    url = NSURL.fileURLWithPath_(str(path))
    src = Quartz.CGImageSourceCreateWithURL(url, None)
    cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    W, H = Quartz.CGImageGetWidth(cg), Quartz.CGImageGetHeight(cg)

    def pixels(r):   # Vision boxes are 0-1 with the origin at the bottom left
        (x, y), (w, h) = r.origin, r.size
        return [round(x * W, 1), round((1 - y - h) * H, 1), round(w * W, 1), round(h * H, 1)]

    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(True)
    req.setMinimumTextHeight_(0.008)
    if languages:
        req.setRecognitionLanguages_(languages)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(f"Vision could not read the picture: {err}")
    out = []
    for obs in req.results() or []:
        best = obs.topCandidates_(1)
        if not best:
            continue
        best = best[0]
        s = str(best.string())
        words = []
        for m in re.finditer(r"\S+", s):
            box, _ = best.boundingBoxForRange_error_((m.start(), m.end() - m.start()), None)
            if box is not None:
                words.append({"text": m.group(), "box": pixels(box.boundingBox())})
        out.append({"text": s, "confidence": round(float(best.confidence()), 3),
                    "box": pixels(obs.boundingBox()), "words": words})
    return out


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(lines(sys.argv[1]), indent=1))
