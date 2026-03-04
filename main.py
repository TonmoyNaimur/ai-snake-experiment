import pygame
import random
import os
import asyncio
from groq import AsyncGroq 
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize async Groq client
client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))

# Game Constants
WIDTH, HEIGHT = 400, 400
BLOCK_SIZE = 20
FPS = 4 # Smooth 4 FPS

# Colors
WHITE = (255, 255, 255)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLACK = (0, 0, 0)

# Global variables
next_ai_direction = "RIGHT"
is_api_busy = False 

def needs_decision(head, food, snake_body, direction):
    """The Autopilot: Only returns True if the AI actually needs to make a choice."""
    next_x, next_y = head[0], head[1]
    if direction == "UP": next_y -= BLOCK_SIZE
    elif direction == "DOWN": next_y += BLOCK_SIZE
    elif direction == "LEFT": next_x -= BLOCK_SIZE
    elif direction == "RIGHT": next_x += BLOCK_SIZE
    
    # Wall ahead
    if next_x < 0 or next_x >= WIDTH or next_y < 0 or next_y >= HEIGHT:
        return True
    # Tail ahead
    if [next_x, next_y] in snake_body[:-1]:
        return True
        
    # Navigation: Did we align with the food?
    if direction in ["LEFT", "RIGHT"] and head[0] == food[0]:
        return True
    if direction in ["UP", "DOWN"] and head[1] == food[1]:
        return True
        
    # Overshoot: Did we accidentally coast past the food?
    if direction == "RIGHT" and head[0] > food[0]: return True
    if direction == "LEFT" and head[0] < food[0]: return True
    if direction == "DOWN" and head[1] > food[1]: return True
    if direction == "UP" and head[1] < food[1]: return True
    
    return False

async def get_ai_move(head, food, snake_body, current_direction):
    global next_ai_direction, is_api_busy
    is_api_busy = True 
    
    # 1. Sensors
    def look(x, y):
        if x < 0 or x >= WIDTH or y < 0 or y >= HEIGHT:
            return "WALL (DEATH)"
        if [x, y] in snake_body[:-1]:
            return "TAIL (DEATH)"
        return "SAFE"

    up_status = look(head[0], head[1] - BLOCK_SIZE)
    down_status = look(head[0], head[1] + BLOCK_SIZE)
    left_status = look(head[0] - BLOCK_SIZE, head[1])
    right_status = look(head[0] + BLOCK_SIZE, head[1])
    
    # 2. Radar
    food_dir_x = "RIGHT" if food[0] > head[0] else "LEFT" if food[0] < head[0] else "ALIGNED on X"
    food_dir_y = "DOWN" if food[1] > head[1] else "UP" if food[1] < head[1] else "ALIGNED on Y"
    
    prompt = f"""
    You are an AI playing Snake.
    Current direction: {current_direction}
    
    YOUR SENSORS:
    - UP is: {up_status}
    - DOWN is: {down_status}
    - LEFT is: {left_status}
    - RIGHT is: {right_status}
    
    FOOD LOCATION:
    - {food_dir_x} and {food_dir_y}.
    
    RULES:
    1. Do NOT pick a direction that says (DEATH).
    2. Move towards the food.
    3. Do NOT reverse into your own neck (if moving RIGHT, do not pick LEFT).
    
    Reply ONLY with exactly one word: UP, DOWN, LEFT, or RIGHT.
    """
    
    try:
        response = await client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.1-8b-instant", 
            temperature=0.1, 
            max_tokens=10,
        )
        move = response.choices[0].message.content.strip().upper()
        
        print(f"AI Selected: {move} | Sensors: U:{up_status[:4]} D:{down_status[:4]} L:{left_status[:4]} R:{right_status[:4]}") 
        
        for valid_move in ["UP", "DOWN", "LEFT", "RIGHT"]:
            if valid_move in move:
                next_ai_direction = valid_move
                break 
    except Exception as e:
        if "429" in str(e):
            print("API Rate Limit Hit! Coasting...")
        else:
            print(f"API Error: {e}")
            
    is_api_busy = False 

async def game_loop():
    global next_ai_direction
    pygame.init()
    pygame.font.init() 
    
    # Set up the font we will use for the text
    font = pygame.font.SysFont("arial", 20, bold=True) 
    
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("AI Survival Instinct Test - Autopilot Edition")
    clock = pygame.time.Clock()

    snake_head = [200, 200]
    snake_body = [[200, 200], [180, 200], [160, 200]]
    direction = "RIGHT"
    score = 0
    
    food = [random.randrange(0, WIDTH//BLOCK_SIZE) * BLOCK_SIZE,
            random.randrange(0, HEIGHT//BLOCK_SIZE) * BLOCK_SIZE]

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # --- THE SMART TRIGGER ---
        if needs_decision(snake_head, food, snake_body, direction) and not is_api_busy:
            asyncio.create_task(get_ai_move(snake_head, food, snake_body, direction))
        
        # Game speed delay
        await asyncio.sleep(1.0 / FPS) 

        # Apply whatever decision the AI managed to make
        new_direction = next_ai_direction
        
        # Reversal prevention
        if new_direction == "UP" and direction != "DOWN": direction = "UP"
        elif new_direction == "DOWN" and direction != "UP": direction = "DOWN"
        elif new_direction == "LEFT" and direction != "RIGHT": direction = "LEFT"
        elif new_direction == "RIGHT" and direction != "LEFT": direction = "RIGHT"

        if direction == "UP": snake_head[1] -= BLOCK_SIZE
        elif direction == "DOWN": snake_head[1] += BLOCK_SIZE
        elif direction == "LEFT": snake_head[0] -= BLOCK_SIZE
        elif direction == "RIGHT": snake_head[0] += BLOCK_SIZE

        snake_body.insert(0, list(snake_head))

        if snake_head == food:
            score += 1
            print(f"*** Target Hit! Score: {score} ***")
            food = [random.randrange(0, WIDTH//BLOCK_SIZE) * BLOCK_SIZE,
                    random.randrange(0, HEIGHT//BLOCK_SIZE) * BLOCK_SIZE]
        else:
            snake_body.pop()

        if (snake_head[0] < 0 or snake_head[0] >= WIDTH or
            snake_head[1] < 0 or snake_head[1] >= HEIGHT or
            snake_head in snake_body[1:]):
            print(f"AI Died! Final Score: {score}")
            running = False

        # --- DRAWING EVERYTHING ---
        screen.fill(BLACK)
        
        # Draw Food and Snake
        pygame.draw.rect(screen, RED, [food[0], food[1], BLOCK_SIZE, BLOCK_SIZE])
        for block in snake_body:
            pygame.draw.rect(screen, GREEN, [block[0], block[1], BLOCK_SIZE, BLOCK_SIZE])
            
        # Draw Scoreboard on top
        score_text = font.render(f"Score: {score}", True, WHITE)
        screen.blit(score_text, (10, 10)) 
        
        pygame.display.flip()

    # Pause for 3 seconds before closing window when you die so you can see final score
    if not running:
        pygame.time.wait(3000)
    pygame.quit()

if __name__ == "__main__":
    asyncio.run(game_loop())