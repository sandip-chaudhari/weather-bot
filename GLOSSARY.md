# weather-bot

A chat bot that answers a small group's weather questions in plain language, run on the owner's laptop.

## Language

**Member**:
A person in the group who asks weather-bot questions.
_Avoid_: user, account

**Chat**:
One sequence of questions and answers on a single page load; a refresh starts a new Chat.
_Avoid_: session, conversation history

**Place**:
The location a question is about. A place named in the question comes before the browser's location.
_Avoid_: city, location

**Forecast window**:
The period from now to 16 days ahead, the only period weather-bot answers about.
_Avoid_: range, horizon

**Off-topic question**:
A question that isn't about weather or weather-related advice; weather-bot declines it.
_Avoid_: invalid query
