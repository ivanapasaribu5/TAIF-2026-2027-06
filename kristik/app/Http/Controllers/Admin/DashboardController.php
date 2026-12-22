<?php

namespace App\Http\Controllers\Admin;

use Auth;
use App\Models\MyDesign;
use App\Http\Controllers\Controller;
use Illuminate\Http\Request;
use GuzzleHttp\Client;

class DashboardController extends Controller
{
    public function index() {
        return view('dashboard.admin.dashboard');
    }

    public function dyoIndex() {
        $data = MyDesign::orderBy('created_at', 'desc')->paginate(20);

        return view('dashboard.admin.dyo', compact('data'));
    }

    public function dyoDownload($code) {
        $design = MyDesign::where('code', $code)->first();
        
        if ($design) {
            $file = $design->img_component;
            $header = ['refresh' => 0, 'url' => route('admin.dyo')];

            if (\Storage::disk('public')->exists($file)) {
                $design->dl_count += 1;
                $design->save();

                return \Storage::disk('public')->download($file, '', $header);
            }
        }
        
        abort(404, 'File Tidak Ditemukan!');
    }

    public function userSettings() {
        $data = Auth::user();

        return view('dashboard.user.settings', compact('data'));
    }

    public function updateUserInfo(Request $request) {
        $user = Auth::user();
        $user->update([
            'email' => $request->email,
            'name' => $request->first_name,
            'last_name' => $request->last_name,
        ]);
        
        if (!is_null($request->password)) {
            $user->password = \Hash::make($request->password);
            $user->save();
        }
        
        return redirect()->back();
    }
}
