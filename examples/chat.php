<?php
// Ask the assistant from a PHP / Laravel / WordPress backend.
// The key stays on the server: never print it in a page or in JavaScript.
function ask_assistant(string $question, string $userId, ?int $conversationId = null): array
{
    $curl = curl_init(getenv('CHATBOT_URL') . '/api/v1/integration/chat');
    curl_setopt_array($curl, [
        CURLOPT_POST => true,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 300, // a CPU server may need a minute
        CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'X-API-Key: ' . getenv('CHATBOT_KEY')],
        CURLOPT_POSTFIELDS => json_encode([
            'question' => $question,
            'user_id' => $userId,               // your own customer id
            'conversation_id' => $conversationId, // from the previous reply, to continue it
        ]),
    ]);
    $body = curl_exec($curl);
    $status = curl_getinfo($curl, CURLINFO_HTTP_CODE);
    if ($status !== 200) {
        throw new RuntimeException("Assistant error, HTTP $status");
    }
    return json_decode($body, true); // answer, sources, grounded, conversation_id
}
