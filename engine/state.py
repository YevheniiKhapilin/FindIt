from collections import deque


class SearchState:
    def __init__(self):
        self.recent = deque(maxlen=5)
        self.last = None
        self.found = False

    def update(self, hit, now):
        expired = self.last is not None and now - self.last >= 2
        was_found = self.found
        if expired:
            self.__init__()
        self.recent.append(hit)
        if hit:
            self.last = now
        if sum(self.recent) >= 3:
            self.found = True
        if self.found:
            return "found"
        if expired and was_found and not hit:
            return "lost"
        return "candidate" if any(self.recent) else "scanning"


def compete(target, other, threshold, photo=False):
    # Visual prompts do not share the calibration of LVIS text scores.
    return target >= threshold and (photo or target + 0.05 >= other)
