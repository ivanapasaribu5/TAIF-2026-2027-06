<?php

namespace App\Http\Controllers\Auth;

use App\Http\Controllers\Controller;
use App\Providers\RouteServiceProvider;
use Illuminate\Foundation\Auth\AuthenticatesUsers;
use Illuminate\Http\Request;

class LoginController extends Controller
{
    /*
    |--------------------------------------------------------------------------
    | Login Controller
    |--------------------------------------------------------------------------
    |
    | This controller handles authenticating users for the application and
    | redirecting them to your home screen. The controller uses a trait
    | to conveniently provide its functionality to your applications.
    |
    */

    use AuthenticatesUsers {
        logout as doLogout;
    }

    
    /**
     * Create a new controller instance.
     *
     * @return void
     */
    public function __construct()
    {
        $this->middleware('guest')->except('logout');
        // $this->middleware('auth')->only('getToken');
    }

    /**
     * Where to redirect users after login.
     *
     * @var string
     */
    protected function authenticated(Request $request, $user) {
        $token = $this->getToken($user);

        if ($user->hasRole('user')) {
            return redirect()->route('user.index')->with('token', $token);
        }
        if ($user->hasRole('administrator')) {
            return redirect()->route('admin.index')->with('token', $token);
        }
    }

    public function logout(Request $request) {
        \Session::flush();
        $this->doLogout($request);

        return redirect()->route('login');
    }

    private function getToken($user) {
        auth()->setDefaultDriver('api');
        $this->middleware('auth');
        $token = auth()->login($user);

        return $token;
    }
}
