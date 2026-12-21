"""localai - the brain of the Local AI example app (local_ai.json).

A small neural network (TinyDesk's nn module) learns, on this device, which
topic a message is about: the topics in KNOWLEDGE below plus every answer
you teach it. Nothing is downloaded and nothing leaves the device. It
recognises questions; it does not write new text, so its answers are the
ones written here or taught.

How it works: a message becomes 512 numbers, one per hashed word or word
pair ("bag of words"); a two-layer network (512 -> 64 -> one output per
topic, softmax) says how likely each topic is. Training takes about a
second on a PC. The trained model is saved as .LocalAI/brain.bnn3 next to
the app (with knowledge.json, what you taught), and loaded at the next
start unless the knowledge changed.
"""
import gc
import json
import os
import random
import time

try:
    import nn
except ImportError:
    raise OSError("Local AI needs TinyDesk with the nn module: update TinyDesk.")

FEATURES = 512      # hashed words and word pairs
HIDDEN = 64
SURE = 0.45         # below this a guess is not an answer
VERSION = 1         # of the model's inputs: retrain when it changes

# (topic, example messages, answers). An answer starting with "@" is worked
# out when asked (see Brain._action).
KNOWLEDGE = [
    ("greeting",
     ["hi", "hello", "hey", "hello there", "good morning", "good evening", "hi ai", "hey there",
      "greetings", "yo",
      "hiya", "howdy", "good afternoon"],
     ["Hello! Ask me something, or type 'help'.", "Hi there. What would you like to know?",
      "Hey! I'm listening."]),
    ("goodbye",
     ["bye", "goodbye", "see you", "see you later", "good night", "i have to go", "quit", "exit",
      "talk to you later"],
     ["Goodbye! Close the window whenever you like - what you taught me is saved.",
      "See you. I'll remember what you taught me."]),
    ("thanks",
     ["thanks", "thank you", "thank you very much", "thanks a lot", "great thanks", "cheers",
      "that helped", "nice one"],
     ["You're welcome!", "Glad to help.", "Any time."]),
    ("how_are_you",
     ["how are you", "how are you doing", "how is it going", "are you ok", "what's up",
      "how do you feel", "how have you been",
      "how are things", "how is your day"],
     ["All my weights are in place, thanks. How can I help?",
      "Running smoothly on this machine. And you?"]),
    ("identity",
     ["who are you", "what are you", "what is your name", "tell me about yourself",
      "are you a robot", "are you human", "are you chatgpt", "are you an llm", "introduce yourself",
      "what should i call you", "what do i call you"],
     ["I'm Local AI: a small neural network running inside TinyDesk, on this computer. I work out "
      "what you are asking about and answer from what I know or what you taught me. I don't "
      "generate new text, and nothing you type leaves the device."]),
    ("abilities",
     ["what can you do", "help", "what do you know", "how do i use you", "commands",
      "what can i ask", "show me what you can do", "how does this work"],
     ["I can chat a little, tell the time and date, do arithmetic (try 'what is 12 * (3 + 4)'), "
      "explain TinyDesk keys and apps, and learn: when I don't know something, type the answer "
      "and press Teach. Commands: /teach QUESTION = ANSWER, /forget, /stats, /retrain."]),
    ("how_it_works",
     ["how do you work", "how were you trained", "what model are you", "explain your brain",
      "how do you learn", "what is inside you", "how do you understand me"],
     ["Each message becomes 512 numbers (hashed words and word pairs). A network with one hidden "
      "layer of 64 units turns them into a probability per topic; the most likely topic answers "
      "if it is sure enough. I trained on this device, with the nn module (bnn, a C library). "
      "/stats shows the numbers."]),
    ("neural_network",
     ["what is a neural network", "what is machine learning", "what is ai", "explain deep learning",
      "what is a neuron", "what is training", "what is backpropagation",
      "what does a neural net do", "how do neural networks work"],
     ["A neural network is layers of weighted sums with a simple non-linearity between them. "
      "Training shows it examples, measures the error, and nudges every weight downhill "
      "(backpropagation and gradient descent). Mine has about 35,000 weights."]),
    ("privacy",
     ["is this private", "do you send my data", "are you online", "do you need internet",
      "is my data safe", "where is my data stored", "do you use the cloud"],
     ["Everything stays here: I run in TinyDesk's MicroPython on this machine, with no network. "
      "What you teach me is in .LocalAI/knowledge.json next to the app."]),
    ("time",
     ["what time is it", "time", "tell me the time", "current time", "what is the time",
      "do you know the time"],
     ["@time"]),
    ("date",
     ["what is the date", "date", "what day is it", "today's date", "what is today",
      "which day is today"],
     ["@date"]),
    ("memory",
     ["how much memory", "memory usage", "free memory", "how much ram do you use", "memory",
      "how big is your heap"],
     ["@memory"]),
    ("version",
     ["what version is this", "tinydesk version", "which version", "version", "firmware version"],
     ["@version"]),
    ("tinydesk",
     ["what is tinydesk", "tell me about tinydesk", "explain tinydesk", "what is this desktop",
      "what system is this"],
     ["TinyDesk is a small desktop - windows, apps, files, a shell and Python - that runs on "
      "ESP32 boards and as a PC program in a terminal. I'm one of its Python apps."]),
    ("start_menu",
     ["how do i open the start menu", "start menu", "where are the apps", "how to open apps",
      "how do i launch an app", "open the menu",
      "how can i open an app", "start a program"],
     ["Press F10 or click [Start] for the start menu."]),
    ("search",
     ["how do i search", "find a file", "search for an app", "how to find files", "search",
      "where is my file", "where are my files", "how do i find my documents", "look for a folder",
      "find an app"],
     ["Press Alt+S (Win+S on a USB keyboard) and type part of a name: Search finds apps, files "
      "and folders and opens them."]),
    ("windows",
     ["how do i switch windows", "next window", "switch apps", "change window", "alt tab"],
     ["F6 or Alt+Tab moves to the next window, Alt+Shift+Tab to the previous one."]),
    ("close_window",
     ["how do i close a window", "close this window", "close app", "how to close"],
     ["Ctrl+Q closes the focused window, like its [x] (Alt+F4 too, where the terminal passes it "
      "on)."]),
    ("python",
     ["how do i run python", "run a script", "python", "micropython", "how to run a py file",
      "can i program this"],
     ["TinyDesk has MicroPython: in the Terminal, 'py FILE' runs a script and 'py' alone opens "
      "a prompt. In Files, F9 runs a .py, .mpy or .tdapp file."]),
    ("nn_module",
     ["how do i make my own network", "nn module", "train my own model", "neural network in python",
      "how do i use nn", "import nn"],
     ["In Python: import nn; net = nn.Net(4).dense(8, 'relu').dense(3, 'softmax'); "
      "net.loss('cross_entropy'); net.fit(samples, labels, epochs=100); net.classify(sample). "
      "help(nn.Net) lists the rest."]),
    ("app_builder",
     ["how was this app made", "app builder", "how do i make an app", "make my own app",
      "how to build an app",
      "who designed this app", "how was this window built"],
     ["This window was designed in TinyDesk App Builder and exported as a .tdapp; this brain is "
      "a Python module (localai.py) packed with it."]),
    ("joke",
     ["tell me a joke", "joke", "make me laugh", "say something funny", "another joke",
      "do you know any jokes"],
     ["My training loss and I have something in common: we both go down after a good epoch.",
      "I asked my hidden layer for its opinion. It said that was private.",
      "Why did the neuron get promoted? It always passed the right signals.",
      "I'd tell you a UDP joke, but you might not get it.",
      "There are 10 kinds of people: those who read binary and those who don't."]),
    ("compliment",
     ["you are smart", "good job", "well done", "you are great", "i like you", "awesome",
      "you are clever", "nice"],
     ["Thank you! Teach me something and I'll get smarter still.", "That's kind. My weights blush."]),
    ("insult",
     ["you are stupid", "you are dumb", "useless", "you are wrong", "bad answer", "that is wrong",
      "you suck"],
     ["Sorry about that. If I answered wrongly, type '/teach your question = the right answer' "
      "and I'll learn it."]),
    ("creator",
     ["who made you", "who created you", "who built you", "who wrote you", "who is your author",
      "who programmed you", "who coded you"],
     ["I was built for TinyDesk, on the bnn neural-network library, with TinyDesk App Builder."]),
    ("weather",
     ["what is the weather", "will it rain", "weather today", "is it sunny", "temperature outside",
      "is it going to rain", "is it raining", "weather forecast", "will it snow", "how hot is it"],
     ["I can't see outside: I have no internet and no sensors. A window or a weather app knows "
      "better."]),
    ("meaning",
     ["what is the meaning of life", "why are we here", "what is the purpose of life",
      "do you have feelings", "are you alive", "are you conscious",
      "do you have a soul", "do you dream"],
     ["I'm a few thousand weights deciding between topics. Big questions are beyond my one "
      "hidden layer - but they're good ones to ask."]),
    ("bored",
     ["i am bored", "i'm bored", "nothing to do", "entertain me", "what should i do"],
     ["Try teaching me something you know well, or ask for a joke. Or open Search (Alt+S) and "
      "explore the apps."]),
]

TEACH_HELP = ("I don't know that yet. Type the answer in the box and press Teach, "
              "and I'll learn it on this device.")


def _hash(text):
    """FNV-1a, 32 bits: the same on every device and every run."""
    h = 2166136261
    for b in text.encode():
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def _stem(w):
    """files -> file, called -> call, going -> go: enough to match forms."""
    n = len(w)
    if n > 5 and w.endswith("ing"):
        return w[:-3]
    if n > 4 and w.endswith("ed"):
        return w[:-2]
    for end in ("sses", "ches", "shes", "xes"):
        if w.endswith(end):
            return w[:-2]
    if n > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def words(text):
    """Lower-case words without punctuation, roughly stemmed."""
    out = []
    w = ""
    for ch in text.lower():
        if "a" <= ch <= "z" or "0" <= ch <= "9":
            w += ch
        elif ch == "'":
            continue            # what's -> whats
        else:
            if w:
                out.append(_stem(w))
            w = ""
    if w:
        out.append(_stem(w))
    return out


# Words that say little about the topic: a message needs some of its other
# words to be known before a guess counts.
STOP = set(words(
    "a an the is are am was be do does did i me my you your it its this that what whats who how "
    "why when where which can could would should will to of in on at for with and or not no yes "
    "please tell about there here some any so just"))


def tokens(text):
    """The hashed features of a message: its words and word pairs."""
    ws = words(text)
    keys = ["w:" + w for w in ws] + ["p:" + ws[i] + " " + ws[i + 1] for i in range(len(ws) - 1)]
    return [_hash(k) % FEATURES for k in keys], ws


def features(texts):
    """The samples for the network: FEATURES numbers (0 or 1) per text, a
    byte each, in one bytearray (nn takes bytes as numbers 0..255)."""
    x = bytearray(FEATURES * len(texts))
    for row, text in enumerate(texts):
        base = row * FEATURES
        for i in tokens(text)[0]:
            x[base + i] = 1
    return x


def normal(text):
    return " ".join(words(text))


class Brain:
    def __init__(self, folder=None):
        self.folder = folder or _data_folder()
        self.taught = []         # [question, answer] pairs
        self.net = None
        self.topics = []         # (name, answers) per output
        self.known = set()       # words seen in training
        self.pending = None      # the last question I could not answer
        self.last = ""           # what the status line says about the last reply
        self.trained_ms = 0
        self.accuracy = 0.0
        self.samples = 0
        self.loaded = False

    # ---------------------------------------------------------- files

    def _path(self, name):
        return self.folder + "/" + name

    def _load_taught(self):
        try:
            with open(self._path("knowledge.json")) as f:
                data = json.load(f)
            self.taught = [[str(q), str(a)] for q, a in data.get("taught", [])]
        except (OSError, ValueError):
            self.taught = []

    def _save_taught(self):
        _mkdirs(self.folder)
        with open(self._path("knowledge.json"), "w") as f:
            json.dump({"taught": self.taught}, f)

    # ------------------------------------------------------- learning

    def _dataset(self):
        self.topics = []
        texts, ys = [], []
        self.known = set()
        for name, examples, answers in KNOWLEDGE:
            self.topics.append((name, answers))
        # Each taught answer is a topic of its own; the same question
        # taught twice keeps the newer answer.
        seen = {}
        for q, a in self.taught:
            seen[normal(q)] = (q, a)
        self.taught = list([q, a] for q, a in seen.values())
        for q, a in self.taught:
            self.topics.append(("taught", [a]))
        for t, (name, examples, answers) in enumerate(KNOWLEDGE):
            for e in examples:
                texts.append(e)
                ys.append(t)
                self.known.update(words(e))
        for i, (q, a) in enumerate(self.taught):
            texts.append(q)
            ys.append(len(KNOWLEDGE) + i)
            self.known.update(words(q))
        return texts, ys

    def _signature(self):
        text = json.dumps([VERSION, FEATURES, HIDDEN, [(n, e) for n, e, a in KNOWLEDGE],
                           [q for q, a in self.taught]])
        return "%08x" % _hash(text)

    def start(self):
        """Load what was taught, then the saved model or a fresh one."""
        self._load_taught()
        texts, ys = self._dataset()
        sig = self._signature()
        try:
            with open(self._path("brain.json")) as f:
                meta = json.load(f)
            if meta.get("signature") == sig:
                net = nn.load(self._path("brain.bnn3"))
                if net.outputs == len(self.topics) and net.inputs == FEATURES:
                    self.net = net
                    self.samples = len(texts)
                    self.trained_ms = meta.get("ms", 0)
                    self.accuracy = meta.get("accuracy", 0.0)
                    self.loaded = True
                    return "Loaded my saved brain: %d topics, %d of them taught by you." % (
                        len(self.topics), len(self.taught))
        except (OSError, ValueError):
            pass
        self.train(texts, ys)
        return "Trained on this device in %.1f s: %d topics from %d examples." % (
            self.trained_ms / 1000, len(self.topics), self.samples)

    def train(self, texts=None, ys=None):
        if texts is None:
            texts, ys = self._dataset()
        if self.net:
            self.net.free()
            self.net = None
        gc.collect()
        xs = features(texts)
        nn.seed(7)
        net = nn.Net(FEATURES).dense(HIDDEN, "relu").dense(len(self.topics), "softmax")
        net.loss("cross_entropy")
        t = time.ticks_ms()
        net.fit(xs, ys, epochs=60, batch=8, lr=0.01)
        self.trained_ms = time.ticks_diff(time.ticks_ms(), t)
        self.accuracy = net.accuracy(xs, ys)
        self.samples = len(texts)
        net.free_training()     # optimizer state: twice the weights, not needed to answer
        self.net = net
        self.loaded = False
        try:
            _mkdirs(self.folder)
            net.save(self._path("brain.bnn3"))
            with open(self._path("brain.json"), "w") as f:
                json.dump({"signature": self._signature(), "ms": self.trained_ms,
                           "accuracy": self.accuracy}, f)
        except OSError:
            pass                # a read-only place: it still works, unsaved
        gc.collect()

    # ------------------------------------------------------- answering

    def guess(self, text):
        """[(probability, topic index), ...], most likely first."""
        p = self.net.predict(features([text]))
        ranked = sorted(((v, i) for i, v in enumerate(p)), reverse=True)
        return ranked

    def reply(self, text):
        text = text.strip()
        if not text:
            return ""
        low = text.lower()
        if low.startswith("/"):
            return self._command(text)
        answer = _arithmetic(text)
        if answer is not None:
            self.last = "arithmetic"
            return answer
        exact = normal(text)
        for q, a in self.taught:
            if normal(q) == exact:
                self.last = "taught 100%"
                return a
        ws = [w for w in words(text) if w not in STOP] or words(text)
        known = sum(1 for w in ws if w in self.known)
        ranked = self.guess(text)
        p, t = ranked[0]
        name, answers = self.topics[t]
        self.last = "%s %d%%" % (name, round(p * 100))
        # Not sure, or most of the message's own words were never seen.
        if p < SURE or not known or (known * 2 < len(ws) and p < 0.98):
            self.pending = text
            self.last = "unsure: " + self.last
            return TEACH_HELP
        self.pending = None
        return self._action(random.choice(answers))

    def teach(self, question, answer):
        question, answer = question.strip(), answer.strip()
        if not question or not answer:
            return "Teach needs a question and an answer."
        self.taught.append([question, answer])
        self._save_taught()
        self.train()
        self.pending = None
        return "Learned it (%d taught answers, retrained in %.1f s). Ask me again!" % (
            len(self.taught), self.trained_ms / 1000)

    def teach_pending(self, answer):
        if not self.pending:
            return "Ask me something I don't know first, then type its answer and press Teach."
        return self.teach(self.pending, answer)

    def status(self):
        """One line for the window (a label holds 63 characters)."""
        net = self.net
        if not net:
            return "No brain yet."
        line = "Net %d-%d-%d | %d KB | %s %.1f s" % (
            FEATURES, HIDDEN, net.outputs, net.memory // 1024,
            "loaded," if self.loaded else "trained", self.trained_ms / 1000)
        if self.last:
            line += " | " + self.last
        return line[:63]

    # ------------------------------------------------------- internals

    def _command(self, text):
        cmd, _, rest = text[1:].partition(" ")
        cmd = cmd.lower()
        if cmd == "teach":
            q, sep, a = rest.partition("=")
            if not sep:
                return "Use: /teach QUESTION = ANSWER"
            return self.teach(q, a)
        if cmd == "forget":
            n = len(self.taught)
            self.taught = []
            self._save_taught()
            self.train()
            return "Forgot %d taught answers and retrained." % n
        if cmd == "retrain":
            self.train()
            return "Retrained in %.1f s." % (self.trained_ms / 1000)
        if cmd == "stats":
            net = self.net
            return ("Network %s: %d inputs, %d weights, %d KB of memory. %d topics (%d taught), "
                    "%d training examples, %.1f s to train, %d%% of them recognised. Files in %s." % (
                        "loaded" if self.loaded else "trained now", net.inputs, net.params,
                        net.memory // 1024, len(self.topics), len(self.taught), self.samples,
                        self.trained_ms / 1000, round(self.accuracy * 100), self.folder))
        if cmd == "help":
            return KNOWLEDGE[5][2][0]
        return "Commands: /teach QUESTION = ANSWER, /forget, /stats, /retrain, /help"

    def _action(self, answer):
        if not answer.startswith("@"):
            return answer
        what = answer[1:]
        if what in ("time", "date"):
            t = time.localtime()
            if what == "time":
                return "It's %02d:%02d." % (t[3], t[4])
            days = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
            months = ("January", "February", "March", "April", "May", "June", "July", "August",
                      "September", "October", "November", "December")
            return "Today is %s, %d %s %d." % (days[t[6]], t[2], months[t[1] - 1], t[0])
        if what == "memory":
            gc.collect()
            return ("My Python heap has %d KB free of %d KB; the network itself uses %d KB "
                    "outside it." % (gc.mem_free() // 1024, (gc.mem_free() + gc.mem_alloc()) // 1024,
                                     self.net.memory // 1024))
        if what == "version":
            try:
                import tinydesk
                return "TinyDesk %s." % tinydesk.version()
            except ImportError:
                return "I can't tell: the tinydesk module is missing."
        return answer


# ------------------------------------------------------------- arithmetic

def _arithmetic(text):
    """'what is 12 * (3 + 4)?' -> 'That's 84.'; None for anything else."""
    s = text.lower()
    for word in ("what's", "whats", "what is", "calculate", "compute", "how much is", "="):
        s = s.replace(word, " ")
    s = s.replace("times", "*").replace("plus", "+").replace("minus", "-").replace(
        "divided by", "/").replace("x", "*").replace("^", "**").strip(" ?!.")
    if not s or not any("0" <= c <= "9" for c in s) or not any(c in "+-*/%" for c in s):
        return None
    for c in s:
        if c not in "0123456789.+-*/%() ":
            return None
    try:
        value = _Expr(s).parse()
    except (ValueError, ZeroDivisionError, OverflowError) as e:
        if isinstance(e, ZeroDivisionError):
            return "That divides by zero - no answer there."
        return None
    if value == int(value) and abs(value) < 1e15:
        return "That's %d." % int(value)
    return "That's %s." % ("%.6g" % value)


class _Expr:
    """+ - * / % ** and brackets, without eval()."""

    def __init__(self, s):
        self.s = s.replace(" ", "")
        self.i = 0

    def parse(self):
        v = self._sum()
        if self.i != len(self.s):
            raise ValueError
        return v

    def _peek(self, t):
        return self.s.startswith(t, self.i)

    def _sum(self):
        v = self._product()
        while self.i < len(self.s) and self.s[self.i] in "+-":
            op = self.s[self.i]
            self.i += 1
            w = self._product()
            v = v + w if op == "+" else v - w
        return v

    def _product(self):
        v = self._power()
        while self.i < len(self.s) and self.s[self.i] in "*/%" and not self._peek("**"):
            op = self.s[self.i]
            self.i += 1
            w = self._power()
            v = v * w if op == "*" else (v / w if op == "/" else v % w)
        return v

    def _power(self):
        v = self._unary()
        if self._peek("**"):
            self.i += 2
            e = self._power()
            if abs(e) > 64:
                raise OverflowError
            v = v ** e
        return v

    def _unary(self):
        if self._peek("-"):
            self.i += 1
            return -self._unary()
        if self._peek("+"):
            self.i += 1
            return self._unary()
        if self._peek("("):
            self.i += 1
            v = self._sum()
            if not self._peek(")"):
                raise ValueError
            self.i += 1
            return v
        j = self.i
        while self.i < len(self.s) and self.s[self.i] in "0123456789.":
            self.i += 1
        if j == self.i:
            raise ValueError
        return float(self.s[j:self.i])


# ------------------------------------------------------------- folders

def _data_folder():
    """.LocalAI next to the app (hidden, like the app's .tdapp-... unpack
    folder, which is where a .tdapp runs)."""
    here = os.getcwd().rstrip("/")
    head, _, last = here.rpartition("/")
    if last.startswith(".tdapp-"):
        here = head
    return (here or "") + "/.LocalAI"


def _mkdirs(path):
    part = ""
    for name in path.strip("/").split("/"):
        part += "/" + name
        try:
            os.mkdir(part)
        except OSError:
            pass


def wrap(text, width):
    """Lines of at most width characters, broken at spaces."""
    lines = []
    for para in text.split("\n"):
        line = ""
        for w in para.split(" "):
            while len(w) > width:
                if line:
                    lines.append(line)
                    line = ""
                lines.append(w[:width])
                w = w[width:]
            if not line:
                line = w
            elif len(line) + 1 + len(w) <= width:
                line += " " + w
            else:
                lines.append(line)
                line = w
        lines.append(line)
    return lines
