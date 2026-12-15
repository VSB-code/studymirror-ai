# API Documentation

The FastAPI application serves `/health` and the versioned routes under `/api/v1`. Open `/docs` while the backend is running for the generated OpenAPI reference.

## Health

### `GET /health`

Returns `{"status":"ok"}` when the application is running.

## Authentication

### `POST /api/v1/auth/register`

Request JSON:

```json
{
  "name": "Ada Learner",
  "email": "ada@example.com",
  "password": "a-long-password"
}
```

Creates an account and returns `access_token`, `token_type`, and the public user fields (`id`, `name`, `email`). Names must contain at least two non-space characters. Passwords must be 6 to 128 characters and fit within bcrypt's 72-byte input limit.

### `POST /api/v1/auth/login`

Request JSON:

```json
{
  "email": "ada@example.com",
  "password": "a-long-password"
}
```

Returns the same token and user shape as registration. Invalid credentials return HTTP 401.

### `GET /api/v1/auth/me`

Requires `Authorization: Bearer <access_token>`. Returns the public fields for the token's user. Missing, invalid, or expired tokens return HTTP 401.

## Documents

All document routes require a bearer token and only return documents owned by the authenticated user.

### `POST /api/v1/documents/upload`

Submit multipart form data with a `.pdf` file and an optional `title`. The maximum upload size is 25 MB. The route returns HTTP 202 with a document whose status is initially `processing`; indexing continues in the FastAPI process after the response. Poll `GET /api/v1/documents/{id}` for `ready` or `failed` status. The current parser extracts selectable PDF text and does not perform OCR on scanned pages.

### `GET /api/v1/documents`

Returns the signed-in user's documents, newest first.

### `GET /api/v1/documents/{id}`

Returns document metadata and its extracted topics.

### `GET /api/v1/documents/{id}/topics`

Returns the topics extracted from that document.

### `DELETE /api/v1/documents/{id}`

Deletes the owned document and dependent rows. Returns HTTP 204.

## Chat

### `POST /api/v1/chat/ask`

Requires a ready document owned by the signed-in user. Request JSON:

```json
{
  "document_id": 1,
  "question": "What is the main idea?",
  "conversation_id": null,
  "simplify": false
}
```

An optional `conversation_id` continues a conversation for the same user and document. The response contains `conversation_id`, `answer`, and citations with database chunk IDs, source page numbers, and snippets. If no answer is supported by the retrieved material, the answer is exactly `Not found in your uploaded materials.` and citations are empty.

### `GET /api/v1/chat/history/{document_id}`

Returns messages from the latest conversation for that document and user, in chronological order.
