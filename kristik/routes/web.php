<?php

use Illuminate\Support\Facades\Route;

Route::get('/test', function() {
    return view('emails.user.reset', ['url' => config('app.url')]);
});

Route::get('/', [
    'as' => 'home',
    'uses' => 'DashboardController@index'
]);
Route::get('/home', [
    'as' => 'home',
    'uses' => 'DashboardController@index'
    // 'uses' => 'HomeController@index'
]);

Auth::routes();

Route::group(['prefix' => 'admin', 'namespace' => 'Admin', 'middleware' => 'role:administrator'], function () {
    Route::get('/dashboard', [
        'as' => 'admin.index',
        'uses' => 'DashboardController@index'
    ]);
    Route::get('/dyo', [
        'as' => 'admin.dyo',
        'uses' => 'DashboardController@dyoIndex'
    ]);
    Route::get('/dyo/download/{code}', [
        'as' => 'admin.dyo.download',
        'uses' => 'DashboardController@dyoDownload'
    ]);
    Route::get('/settings', [
        'as' => 'admin.settings',
        'uses' => 'DashboardController@userSettings'
    ]);
    Route::post('/settings/info', [
        'as' => 'admin.update',
        'uses' => 'DashboardController@updateUserInfo'
    ]);
});

Route::group(['prefix' => 'user', 'middleware' => 'role:user'], function () {
    Route::get('/dashboard', [
        'as' => 'user.index',
        'uses' => 'DashboardController@index'
    ]);
    Route::get('/my-gallery', [
        'as' => 'user.gallery',
        'uses' => 'DashboardController@gallery'
    ]);
    Route::get('/my-gallery/fetch', [
        'as' => 'user.gallery.data',
        'uses' => 'DashboardController@fetch'
    ]);
    Route::get('/my-layouts', [
        'as' => 'user.layouts',
        'uses' => 'DashboardController@layouts'
    ]);
    Route::get('/my-layouts/create', [
        'as' => 'user.layouts.create',
        'uses' => 'DashboardController@createLayout'
    ]);
    Route::get('/my-layouts/fetch', [
        'as' => 'user.layouts.data',
        'uses' => 'DashboardController@fetch'
    ]);
    Route::get('/settings', [
        'as' => 'user.settings',
        'uses' => 'DashboardController@userSettings'
    ]);
    Route::post('/settings/info', [
        'as' => 'user.update',
        'uses' => 'DashboardController@updateUserInfo'
    ]);
    Route::delete('motif/{id}', [
        'as' => 'motif.delete',
        'uses' => 'DashboardController@deleteMotif'
    ]);
    Route::get('motif/{id}/fetch', [
        'as' => 'motif.fetch',
        'uses' => 'DashboardController@fetchItemData'
    ]);
    Route::delete('layout/{id}', [
        'as' => 'layout.delete',
        'uses' => 'DashboardController@deleteLayout'
    ]);
});


