import uuid
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
from contexto_game import WordEngine, GameManager

app = FastAPI(title='Contexto Activity')

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_methods=['*'],
    allow_headers=['*'],
)

engine = WordEngine()
manager = GameManager(engine)


class GuessRequest(BaseModel):
    word: str


@app.on_event('startup')
async def startup():
    print(f'Server ready. Vocab: {len(engine.words)} words, {len(engine.words)} embeddings.')


@app.get('/api/health')
def health():
    return {'status': 'ok', 'words': len(engine.words)}


@app.get('/api/game/new')
def new_game():
    game_id = str(uuid.uuid4())
    game = manager.start_game(game_id, 'activity')
    if not game:
        raise HTTPException(400, 'Could not start game')

    nearby = engine.get_top_nearby(game.target_word, n=3)
    hint_words = [w for w, _ in nearby]

    return {
        'game_id': game_id,
        'hint_words': hint_words,
        'word_length': len(game.target_word),
    }


@app.post('/api/game/{game_id}/guess')
def make_guess(game_id: str, body: GuessRequest):
    word = body.word.lower().strip()

    game = manager.get_game(game_id)
    if not game:
        raise HTTPException(404, 'Game not found')
    if game.is_won():
        raise HTTPException(400, 'Game already won')

    if not engine.is_valid_word(word):
        return {
            'valid': False,
            'guess': word,
            'message': f'"{word}" is not in the word list',
        }

    result = manager.guess(game_id, 'activity', word)
    if not result:
        raise HTTPException(400, 'Guess failed')

    if result['hit']:
        return {
            'valid': True,
            'guess': word,
            'hit': True,
            'rank': result['rank'],
            'similarity': result['similarity'],
            'total_guesses': result['guesses'],
            'target': result['target'],
        }

    return {
        'valid': True,
        'guess': word,
        'hit': False,
        'rank': result['rank'],
        'similarity': result['similarity'],
        'total_guesses': result['total_guesses'],
        'vocab_size': len(engine.words),
    }


@app.get('/api/game/{game_id}')
def game_status(game_id: str):
    game = manager.get_game(game_id)
    if not game:
        raise HTTPException(404, 'Game not found')

    sorted_guesses = sorted(game.guesses, key=lambda g: g['rank'])
    top_guesses = [
        {
            'guess': g['guess'],
            'rank': g['rank'],
            'similarity': g['similarity'],
        }
        for g in sorted_guesses[:5]
    ]

    return {
        'game_id': game_id,
        'target_length': len(game.target_word),
        'total_guesses': len(game.guesses),
        'best_rank': game.best_rank() if game.guesses else None,
        'is_won': game.is_won(),
        'winner': game.winner is not None,
        'top_guesses': top_guesses,
    }


@app.get('/api/game/{game_id}/hint')
def hint(game_id: str):
    game = manager.get_game(game_id)
    if not game:
        raise HTTPException(404, 'Game not found')

    nearby = engine.get_top_nearby(game.target_word, n=5)
    hints = [{'word': w, 'similarity': round(s, 3)} for w, s in nearby]

    return {'hints': hints}


static_dir = os.path.join(os.path.dirname(__file__), 'static')


@app.get('/{full_path:path}')
async def serve_frontend(full_path: str):
    if not os.path.isdir(static_dir):
        return HTMLResponse('<h1>Static directory not found</h1>', 404)
    file_path = os.path.join(static_dir, full_path)
    if os.path.isfile(file_path):
        return FileResponse(file_path)
    index_path = os.path.join(static_dir, 'index.html')
    if os.path.isfile(index_path):
        return FileResponse(index_path, media_type='text/html')
    return HTMLResponse('<h1>Not Found</h1>', 404)
