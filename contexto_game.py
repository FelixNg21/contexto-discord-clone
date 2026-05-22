import os
import random
import numpy as np
from datetime import datetime
from sentence_transformers import SentenceTransformer

WORDS_FILE = os.path.join(os.path.dirname(__file__), 'words.txt')

class WordEngine:
    def __init__(self, words_file=WORDS_FILE):
        self.words = self._load_words(words_file)
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        self.embeddings = self.model.encode(self.words, show_progress_bar=True)
        self.norms = np.linalg.norm(self.embeddings, axis=1, keepdims=True)
        self.normalized = self.embeddings / self.norms
        self.word_to_idx = {w: i for i, w in enumerate(self.words)}

    def _load_words(self, path):
        with open(path) as f:
            return [line.strip().lower() for line in f if line.strip()]

    def get_rank(self, guess, target):
        target_idx = self.word_to_idx[target]
        target_vec = self.normalized[target_idx]
        sims = self.normalized @ target_vec
        guess_vec = self.model.encode([guess])[0]
        guess_vec = guess_vec / np.linalg.norm(guess_vec)
        guess_sim = guess_vec @ target_vec
        rank = int(np.sum(sims > guess_sim)) + 1
        return rank, float(guess_sim)

    def get_top_nearby(self, target, n=5):
        target_idx = self.word_to_idx[target]
        target_vec = self.normalized[target_idx]
        sims = self.normalized @ target_vec
        closest = np.argsort(sims)[::-1][:n]
        return [(self.words[i], float(sims[i])) for i in closest]

    def is_valid_word(self, word):
        return word in self.word_to_idx

    def pick_target(self):
        return random.choice(self.words)


class GameState:
    def __init__(self, target_word, channel_id, started_by):
        self.target_word = target_word
        self.channel_id = channel_id
        self.started_by = started_by
        self.guesses = []
        self.started_at = datetime.now()
        self.winner = None

    def add_guess(self, user_id, guess, rank, similarity):
        self.guesses.append({
            'user_id': user_id,
            'guess': guess,
            'rank': rank,
            'similarity': similarity,
            'timestamp': datetime.now(),
        })

    def is_won(self):
        return self.winner is not None

    def best_rank(self):
        if not self.guesses:
            return None
        return min(g['rank'] for g in self.guesses)


class GameManager:
    def __init__(self, engine):
        self.engine = engine
        self.games = {}

    def start_game(self, channel_id, user_id):
        if channel_id in self.games and self.games[channel_id].is_won() is False:
            return None
        target = self.engine.pick_target()
        game = GameState(target, channel_id, user_id)
        self.games[channel_id] = game
        return game

    def end_game(self, channel_id):
        game = self.games.pop(channel_id, None)
        return game

    def get_game(self, channel_id):
        return self.games.get(channel_id)

    def has_active_game(self, channel_id):
        game = self.games.get(channel_id)
        return game is not None and not game.is_won()

    def guess(self, channel_id, user_id, guess):
        game = self.get_game(channel_id)
        if not game or game.is_won():
            return None

        guess = guess.lower().strip()
        rank, similarity = self.engine.get_rank(guess, game.target_word)
        game.add_guess(user_id, guess, rank, similarity)

        if guess == game.target_word:
            game.winner = user_id
            return {
                'hit': True,
                'rank': rank,
                'similarity': similarity,
                'target': game.target_word,
                'guesses': len(game.guesses),
                'winner': user_id,
            }

        return {
            'hit': False,
            'rank': rank,
            'similarity': similarity,
            'guess': guess,
            'total_guesses': len(game.guesses),
        }
