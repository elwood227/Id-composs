from aiogram.fsm.state import State, StatesGroup


class AdminFlow(StatesGroup):
    add_channel = State()
    edit_channel = State()
    edit_user_note = State()
    broadcast_text = State()
    broadcast_photo = State()
    broadcast_buttons = State()
    broadcast_confirm = State()
