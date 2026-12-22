"""Only reuse equivalent prompts within a license set and index generation."""
from collections import OrderedDict
from copy import deepcopy
import re
from threading import RLock


class EntitlementAwareSemanticCache:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = RLock()
        self.hits = self.misses = 0

    @staticmethod
    def key(scope, question):
        prompt = " ".join(question.lower().strip(" ?.\n").split())
        return scope, re.sub(r"^(what was|what is|tell me) (the )?", "", prompt)

    def get(self, scope, question):
        key = self.key(scope, question)
        with self.lock:
            if key in self.entries:
                self.hits += 1
                self.entries.move_to_end(key)
                return dict(deepcopy(self.entries[key]), cached=True)
            self.misses += 1

    def put(self, scope, question, result):
        with self.lock:
            self.entries[self.key(scope, question)] = deepcopy(result)
            if len(self.entries) > 512:
                self.entries.popitem(last=False)

    def get_stats(self):
        with self.lock:
            return dict(total_entries=len(self.entries), hits=self.hits, misses=self.misses)


_cache = EntitlementAwareSemanticCache()


def get_semantic_cache():
    return _cache
