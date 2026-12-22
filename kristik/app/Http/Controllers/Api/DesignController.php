<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Api\Controller;
use Illuminate\Http\Request;
use App\Models\MyDesign;

class DesignController extends Controller
{
    public function store(Request $request) {
        $request->validate([
            'email' => ['required', 'email'],
            'img_preview' => ['required'],
            'img_component' => ['required', 'max:100000']
        ]); 

        if ($request->img_preview != null) {
            $thumbnail = $request->img_preview;
            // if ( base64_encode(base64_decode($thumbnail, true)) === $thumbnail){
            // if (preg_match('/^[a-zA-Z0-9\/\r\n+]*={0,2}$/', $thumbnail)) {
                $thumbnailExt = explode('/', mime_content_type($thumbnail))[1];
                $thumbnailStr = str_replace("data:image/{$thumbnailExt};base64,", '', $thumbnail);
            // } else {
            //     return response()->json([
            //         'message' => 'Not a valid base64 input string!'
            //     ], 422);
            // }
        }
        
        if ($request->img_component != null) {
            $component = $request->file('img_component');
            $componentExt =  '.' . $component->extension();
        }
        
        $code = strtoupper(uniqid('dyo'));

        $imgPreviewPath = 'design/img-preview/' . $code . '.' . $thumbnailExt;
        \Storage::disk('public')->put($imgPreviewPath, base64_decode($thumbnailStr));
        
        $imgComponentPath = $component->storeAs('design/img-component', $code . $componentExt, 'public');

        $design = MyDesign::create([
            'code' => $code,
            'email' => $request->email,
            'img_preview' => $imgPreviewPath,
            'img_component' => $imgComponentPath
        ]);

        $data = [
            'unique_code' => $design->code
        ];
        
        return response()->json($data, 200);
    }
}
