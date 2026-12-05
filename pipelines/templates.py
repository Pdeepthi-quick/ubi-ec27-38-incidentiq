"""Silver step 2: turn log messages into templates with Drain3.

A template is a message with its changing parts (IDs, IP addresses,
numbers) replaced by <*>. For example:
  "Failed password for invalid user webmaster from 173.234.31.186 port 38926 ssh2"
  -> "Failed password for invalid user <*> from <*> port <*> ssh2"
Counting lines per template is what lets us spot spikes later.
"""

from drain3 import TemplateMiner
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

WILDCARD = "<*>"

# Masking replaces values we already know are variable before Drain3 compares
# messages, so they never split one template into many.
MASKS = [
    MaskingInstruction(r"blk_-?\d+", "*"),  # HDFS block IDs
    MaskingInstruction(r"/?\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?", "*"),  # IP[:port]
    MaskingInstruction(r"(?<![\w.])-?\d+(?![\w.])", "*"),  # standalone numbers
]

# Drain3 settings. similarity 0.4 is the library default; depth 5 (default 4)
# gave better grouping on the Loghub 2k samples with labelled templates.
SIMILARITY_THRESHOLD = 0.4
TREE_DEPTH = 5


def make_template_miner() -> TemplateMiner:
    """Create a Drain3 miner with our masking rules and settings."""
    config = TemplateMinerConfig()
    config.masking_instructions = MASKS
    config.drain_sim_th = SIMILARITY_THRESHOLD
    config.drain_depth = TREE_DEPTH
    config.profiling_enabled = False
    return TemplateMiner(config=config)


def has_fixed_words(template: str) -> bool:
    """True if the template keeps at least one real word (not only <*>)."""
    return any(token != WILDCARD for token in template.split())