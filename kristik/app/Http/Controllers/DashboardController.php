<?php

namespace App\Http\Controllers;

use Auth;
use Illuminate\Http\Request;
use App\User;
use App\Models\Address;
use App\Models\MyPattern;
use App\Models\MyLayout;
use GuzzleHttp\Client;

class DashboardController extends Controller
{
    public function __construct() {
        $this->middleware('auth');  
    }

    public function index() {
        return view('dashboard.user.main');
    }
    
    public function gallery() {
        $data = User::find(Auth::id())->patterns()->orderBy('updated_at', 'desc')->paginate(12);

        return view('dashboard.user.gallery', compact('data'));
    }

    public function layouts() {
        $data = User::find(Auth::id())->layouts()->orderBy('updated_at', 'desc')->paginate(12);

        return view('dashboard.user.layouts', compact('data'));
    }

    public function createLayout() {
        return view('dashboard.user.create_layout_menu');
    }

    public function userSettings() {
        $data = User::find(Auth::id());

        $client = new Client();
        $response = $client->request('GET', 'http://www.emsifa.com/api-wilayah-indonesia/api/provinces.json');
        $statusCode = $response->getStatusCode();
        $provinces = json_decode($response->getBody()->getContents(), true);
        
        return view('dashboard.user.settings', compact('data', 'provinces'));
    }

    public function updateUserInfo(Request $request) {
        $user = Auth::user();
        $user->update([
            'email' => $request->email,
            'name' => $request->first_name,
            'last_name' => $request->last_name,
            'job' => $request->job
        ]);
        
        if (!is_null($request->password)) {
            $user->password = \Hash::make($request->password);
            $user->save();
        }
        
        if (is_null($user->address)) {
            $address = Address::create([
                'province' => $request->province,
                'city' => $request->city,
                'user_id' => $user->id
            ]);
        } else {
            $user->address->province = $request->province;
            $user->address->city = $request->city;

            $user->address->save();
        }

        return redirect()->back();
    }

    public function fetch(Request $request) {
        if ($request->ajax()) {
            $sortType = $request->get('sortType');
            $page = $request->get('page');
        }
        
        if ($sortType == 'date') {
            $sortBy = 'updated_at';
        } else if($sortType == 'size') {
            $sortBy = 'width';
        } else {
            $sortBy = 'type_id';
        }

        if ($request->is('user/my-gallery/*')) {
            $data = User::find(Auth::id())->patterns()->orderBy($sortBy, 'desc')->paginate(12);
            $page = 'Motif';
        } else {
            $data = User::find(Auth::id())->layouts()->orderBy($sortBy, 'desc')->paginate(12);
            $page = 'Kain';
        }

        return view('dashboard.user.data', compact('data', 'page'))->render();
    }

    public function fetchItemData(Request $request, $id) {
        if ($request->ajax()) {
            $data = MyPattern::find($id);

            return response()->json($data);
        }

        abort(400);
    }

    public function deleteMotif(Request $request) {
        $motif = MyPattern::findOrFail($request->id);
    
        \Storage::disk('public')->delete([
            $motif->url,
            $motif->thumbnail_url
        ]);

        $motif->delete();

        return redirect()->back()->with('success', 'Motif berhasil dihapus.');
    }

    public function deleteLayout(Request $request) {
        $layout = MyLayout::findOrFail($request->id);
        
        \Storage::disk('public')->delete([
            $layout->url,
            $layout->thumbnail_url
        ]);

        $layout->delete();

        return redirect()->back()->with('success', 'Kain berhasil dihapus.');
    }
}
