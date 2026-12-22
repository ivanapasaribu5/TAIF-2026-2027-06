<?php

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;

/*
|--------------------------------------------------------------------------
| API Routes
|--------------------------------------------------------------------------
|
| Here is where you can register API routes for your application. These
| routes are loaded by the RouteServiceProvider within a group which
| is assigned the "api" middleware group. Enjoy building your API!
|
*/

// Route::middleware('auth:api')->get('/user', function (Request $request) {
//     return $request->user();
// });

Route::group(['namespace' => 'Api'], function () {
    Route::post('login', 'LoginController');
    Route::group(['middleware' => ['auth']], function () {
        Route::group(['prefix' => 'user'], function() {
            Route::get('/', 'UserController@index');
        });

        Route::group(['prefix' => 'motif'], function () {
            Route::post('/', 'MotifController@save');
            Route::post('{id}', 'MotifController@save');
            Route::get('/', 'MotifController@all');
            Route::get('{id}', 'MotifController@load');
        });
        
        Route::group(['prefix' => 'layout'], function () {
            Route::post('/', 'LayoutController@save');
            Route::post('{id}', 'LayoutController@save');
            Route::get('{id}', 'LayoutController@load');
        });

    });
    
    Route::prefix('design-your-own')->group(function () {
        Route::post('/', 'DesignController@store');
    });
});
