<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Http\Requests\Auth\LoginRequest;
use App\Models\User;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Laravel\Sanctum\PersonalAccessToken;

/** Login untuk aplikasi mobile. Token dikirim di header Authorization: Bearer <token>. */
class AuthTokenController extends Controller
{
    public function login(LoginRequest $request): JsonResponse
    {
        $device = $request->validate(['device_name' => ['sometimes', 'string', 'max:100']])['device_name'] ?? 'mobile';
        $user = $request->authenticateOnce();
        $token = $user->createToken($device, ['*'], now()->addMinutes((int) config('sanctum.expiration')));

        return response()->json([
            'token' => $token->plainTextToken,
            'token_type' => 'Bearer',
            'expires_at' => $token->accessToken->expires_at->toISOString(),
            'user' => $this->userJson($user),
        ]);
    }

    public function me(Request $request): JsonResponse
    {
        return response()->json(['user' => $this->userJson($request->user())]);
    }

    public function logout(Request $request): JsonResponse
    {
        $token = $request->user()->currentAccessToken();
        if ($token instanceof PersonalAccessToken) {
            $token->delete();
        }

        return response()->json(['message' => 'Sudah keluar']);
    }

    private function userJson(User $user): array
    {
        return $user->only('id', 'name', 'email', 'role');
    }
}
